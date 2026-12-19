"""Executor: turns a DispatchPlan into database changes, safely.

Guarantee: a resource is never assigned to two incidents at once.
Three independent layers enforce it:

 1. Each incident is dispatched inside one write transaction
    (BEGIN IMMEDIATE), so its reads and writes are consistent.
 2. Every assignment uses a *conditional* update:
        UPDATE resources SET status='assigned' ... WHERE id=? AND status='available'
    If another dispatcher took the unit first, 0 rows change and the
    executor moves on to the next-nearest candidate.
    (PostgreSQL equivalent: SELECT ... FOR UPDATE SKIP LOCKED.)
 3. A partial UNIQUE index on assignments(resource_id) WHERE released=0
    makes the database itself reject a second active assignment.

Since M4 every write also keeps the pending FCFS queue and the hospital
bookkeeping in step, in the same transaction:

 * unmet unit requests are queued (runtime/pending.py); a missing hospital
   bed is reported and escalated to the supervisor but never queued;
 * the reserved bed is recorded in incident_hospital, and
   discharge_patient returns it;
 * release_incident frees the units and serves the queue with them.

Events (runtime/events.py) are published only after COMMIT, so a
rolled-back transaction publishes nothing.
"""

import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from runtime.events import EventBus, default_bus
from runtime.pending import PendingQueue, PendingRequest, ServedRequest

from .ast_nodes import Program
from .db import connect
from .interpreter import DispatchPlan, plan_for

NO_BED = "no hospital bed available"


class UnknownIncident(LookupError):
    """The incident id does not exist."""


def _new_incident_id(conn):
    # called inside BEGIN IMMEDIATE, so the count cannot change underneath us
    n = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
    return f"INC-{n + 1:04d}"


def _label(kind, capability):
    return f"{kind}" + (f' WITH "{capability}"' if capability else "")


@dataclass(frozen=True)
class Assignment:
    resource_id: str
    kind: str
    capability: str | None
    station: str
    distance_km: float


@dataclass(frozen=True)
class Shortfall:
    """A unit request the executor could not fill.

    AF: `requested` units of (kind, capability) were asked for, only
        `assigned` were found; the rest is queued.
    RI: 0 <= assigned < requested.
    """

    kind: str
    capability: str | None
    requested: int
    assigned: int

    def __post_init__(self):
        if not 0 <= self.assigned < self.requested:
            raise ValueError("a shortfall needs 0 <= assigned < requested")

    @property
    def missing(self) -> int:
        return self.requested - self.assigned

    def __str__(self) -> str:
        return (
            f"needed {self.requested} {_label(self.kind, self.capability)}, "
            f"assigned {self.assigned}"
        )


def _targets(notifications):
    return [n.split(":", 1)[0] for n in notifications]


@dataclass(frozen=True)
class DispatchResult:
    """What the executor did for one incident.

    AF: incident `incident_id` was planned as `plan`; `assignments` are the
        units sent; `hospital` the reserved bed (None if none); `shortfalls`
        the unit requests left under-filled, whose unmet parts are `queued`;
        `hospital_shortfall` explains a missing or substitute bed;
        `escalated` is True iff the fallback radius was searched;
        `notifications` are "target: message" lines.
    RI: no unit id twice; every assignment matches a request of the plan and
        no request got more than it asked for; shortfalls are exactly the
        under-filled requests (shortfall <=> assigned < requested); queued
        has one request per shortfall for its missing units; a hospital or
        hospital_shortfall only when plan.route_needed, and one of them when
        it is; any shortfall notifies the supervisor; escalated => the plan
        has a fallback radius.
    """

    incident_id: str
    plan: DispatchPlan
    assignments: tuple[Assignment, ...] = ()
    hospital: Mapping[str, object] | None = None
    shortfalls: tuple[Shortfall, ...] = ()
    escalated: bool = False
    notifications: tuple[str, ...] = ()
    hospital_shortfall: str | None = None
    queued: tuple[PendingRequest, ...] = ()

    def __post_init__(self):
        for name in ("assignments", "shortfalls", "notifications", "queued"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        if self.hospital is not None:
            object.__setattr__(self, "hospital", MappingProxyType(dict(self.hospital)))
        self._check_rep()

    def _check_rep(self):
        ids = Counter(a.resource_id for a in self.assignments)
        twice = sorted(i for i, n in ids.items() if n > 1)
        if twice:
            raise ValueError(f"unit(s) assigned twice: {', '.join(twice)}")
        got = Counter((a.kind, a.capability) for a in self.assignments)
        for key, n in got.items():
            if key not in self.plan.requests:
                raise ValueError(f"{key} was not requested")
            if n > self.plan.requests[key]:
                raise ValueError(f"{key} got {n}, more than requested")
        expected = {
            (kind, cap, requested, got[(kind, cap)])
            for (kind, cap), requested in self.plan.requests.items()
            if got[(kind, cap)] < requested
        }
        actual = [
            (s.kind, s.capability, s.requested, s.assigned) for s in self.shortfalls
        ]
        if len(actual) != len(set(actual)) or set(actual) != expected:
            raise ValueError("shortfalls do not match the under-filled requests")
        queued = sorted(
            ((q.kind, q.capability or "", q.count_remaining) for q in self.queued)
        )
        missing = sorted(
            (s.kind, s.capability or "", s.missing) for s in self.shortfalls
        )
        if queued != missing or any(
            q.incident_id != self.incident_id for q in self.queued
        ):
            raise ValueError("queued requests do not match the shortfalls")
        has_bed_outcome = (
            self.hospital is not None or self.hospital_shortfall is not None
        )
        if has_bed_outcome != self.plan.route_needed:
            raise ValueError("a hospital outcome exists iff the plan needs a route")
        if (
            self.shortfalls or self.hospital_shortfall
        ) and "supervisor" not in _targets(self.notifications):
            raise ValueError("a shortfall must notify the supervisor")
        if self.escalated and self.plan.fallback_km is None:
            raise ValueError("escalated without a fallback radius")

    def summary(self) -> str:
        lines = [
            f"Incident {self.incident_id}",
            f"  rules fired : {', '.join(self.plan.fired_rules) or '(none)'}",
        ]
        for a in self.assignments:
            cap = f" [{a.capability}]" if a.capability else ""
            lines.append(
                f"  assigned    : {a.resource_id:<7} {a.kind}{cap} from {a.station} "
                f"({a.distance_km:.1f} km)"
            )
        if self.hospital:
            lines.append(
                f"  hospital    : {self.hospital['name']} "
                f"({self.hospital['distance_km']:.1f} km, unit={self.hospital['unit']})"
            )
        if self.escalated:
            lines.append(
                f"  escalation  : search radius expanded to {self.plan.fallback_km:g} km"
            )
        for s in self.all_shortfalls():
            lines.append(f"  SHORTFALL   : {s}")
        for q in self.queued:
            lines.append(
                f"  queued      : {q.count_remaining} {_label(q.kind, q.capability)} "
                f"(request {q.id}, within {q.max_radius_km:g} km)"
            )
        for n in self.notifications:
            lines.append(f"  notify      : {n}")
        return "\n".join(lines)

    def all_shortfalls(self) -> tuple[str, ...]:
        """Unit shortfalls, then the hospital shortfall if any, as text."""
        texts = tuple(str(s) for s in self.shortfalls)
        if self.hospital_shortfall:
            texts += (self.hospital_shortfall,)
        return texts


@dataclass(frozen=True)
class ReleaseResult:
    """What release_incident did.

    AF: the units `released` from `incident_id` (sorted), the pending
        requests they `served`, and the incident's own pending requests
        that were `cancelled`.
    RI: every served unit is one of the released units, at most once.
    """

    incident_id: str
    released: tuple[str, ...] = ()
    served: tuple[ServedRequest, ...] = ()
    cancelled: tuple[PendingRequest, ...] = ()

    def __post_init__(self):
        units = [s.resource_id for s in self.served]
        if len(units) != len(set(units)) or not set(units) <= set(self.released):
            raise ValueError("served units must be distinct released units")


@dataclass(frozen=True)
class BedRelease:
    """A hospital bed returned by discharge_patient."""

    incident_id: str
    hospital_id: str
    unit: str


def _try_assign(conn, incident_id, kind, capability, count, lat, lon, radius_km):
    """Assign up to `count` nearest available units within radius. Returns Assignments."""
    params = [lat, lon, kind]
    cap_clause = ""
    if capability:
        cap_clause = "AND capabilities LIKE ?"
        params.append(f"%,{capability},%")
    params.append(radius_km)
    candidates = conn.execute(
        f"""
        SELECT id, station, distance_km(?, ?, lat, lon) AS d
        FROM resources
        WHERE status = 'available' AND kind = ? {cap_clause}
          AND d <= ?
        ORDER BY d, id
    """,
        params,
    ).fetchall()

    taken: list[Assignment] = []
    for row in candidates:
        if len(taken) == count:
            break
        cur = conn.execute(
            "UPDATE resources SET status='assigned', incident_id=? "
            "WHERE id=? AND status='available'",
            (incident_id, row["id"]),
        )
        if cur.rowcount != 1:  # someone else got it first -> next candidate
            continue
        conn.execute(
            "INSERT INTO assignments (incident_id, resource_id, distance_km) VALUES (?,?,?)",
            (incident_id, row["id"], row["d"]),
        )
        taken.append(Assignment(row["id"], kind, capability, row["station"], row["d"]))
    return taken


def _reserve_hospital(conn, incident_id, unit, lat, lon):
    """Reserve one bed in the nearest hospital (ties: lowest id) and record it."""
    params = [lat, lon]
    unit_clause = ""
    if unit:
        unit_clause = "AND units LIKE ?"
        params.append(f"%,{unit},%")
    rows = conn.execute(
        f"""
        SELECT id, name, distance_km(?, ?, lat, lon) AS d FROM hospitals
        WHERE beds_available > 0 {unit_clause}
        ORDER BY d, id
    """,
        params,
    ).fetchall()
    for row in rows:
        cur = conn.execute(
            "UPDATE hospitals SET beds_available = beds_available - 1 "
            "WHERE id=? AND beds_available > 0",
            (row["id"],),
        )
        if cur.rowcount == 1:
            conn.execute(
                "INSERT INTO incident_hospital (incident_id, hospital_id, unit) "
                "VALUES (?,?,?)",
                (incident_id, row["id"], unit or "general"),
            )
            return {
                "id": row["id"],
                "name": row["name"],
                "distance_km": row["d"],
                "unit": unit or "general",
            }
    return None


def _publish(bus, events):
    for kind, data in events:
        bus.publish(kind, **data)


def dispatch(
    db_path: str, program: Program, incident: dict, bus: EventBus | None = None
) -> DispatchResult:
    """Plan and carry out the response to one incident, atomically.

    Parameters
    ----------
    db_path : str
        SQLite database created by dsl.db.init_db.
    program : Program
        Validated rule set.
    incident : dict
        Incident facts; must contain lat and lon.
    bus : EventBus, optional
        Where events go after commit (default: runtime.events.default_bus()).

    Returns
    -------
    DispatchResult
        Satisfies the DispatchResult rep invariant.

    Notes
    -----
    Pre: incident has numeric lat and lon.
    Post: in one transaction - the incident is stored; each request got the
    nearest available matching units within WITHIN, then FALLBACK; unmet
    parts are queued as pending requests (fallback radius, else WITHIN); at
    most one bed is reserved and recorded in incident_hospital; a missing
    bed is a hospital shortfall (not queued); any shortfall notifies the
    supervisor. On error nothing is written and no event is published.
    """
    plan = plan_for(program, incident)
    bus = bus or default_bus()
    events: list[tuple[str, dict]] = []
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        incident_id = _new_incident_id(conn)
        conn.execute(
            "INSERT INTO incidents (id, payload) VALUES (?, ?)",
            (incident_id, json.dumps(incident)),
        )
        lat, lon = incident["lat"], incident["lon"]
        queue = PendingQueue(conn)
        queue_radius = plan.fallback_km or plan.radius_km

        assignments: list[Assignment] = []
        shortfalls: list[Shortfall] = []
        queued: list[PendingRequest] = []
        escalated = False
        for (kind, cap), count in plan.requests.items():
            got = _try_assign(
                conn, incident_id, kind, cap, count, lat, lon, plan.radius_km
            )
            if len(got) < count and plan.fallback_km:
                escalated = True
                got += _try_assign(
                    conn,
                    incident_id,
                    kind,
                    cap,
                    count - len(got),
                    lat,
                    lon,
                    plan.fallback_km,
                )
            assignments.extend(got)
            for a in got:
                events.append(
                    (
                        "unit_assigned",
                        {
                            "incident_id": incident_id,
                            "unit": a.resource_id,
                            "distance_km": a.distance_km,
                        },
                    )
                )
            if len(got) < count:
                shortfall = Shortfall(kind, cap, count, len(got))
                shortfalls.append(shortfall)
                req = queue.enqueue(
                    incident_id, kind, cap, shortfall.missing, lat, lon, queue_radius
                )
                queued.append(req)
                events.append(
                    (
                        "pending_enqueued",
                        {
                            "request_id": req.id,
                            "incident_id": incident_id,
                            "kind": kind,
                            "capability": cap,
                            "count": req.count_remaining,
                        },
                    )
                )

        hosp = None
        hospital_shortfall = None
        if plan.route_needed:
            hosp = _reserve_hospital(conn, incident_id, plan.hospital_unit, lat, lon)
            if hosp is None and plan.hospital_unit:  # specialist full -> any hospital
                hosp = _reserve_hospital(conn, incident_id, None, lat, lon)
                if hosp:
                    hospital_shortfall = (
                        f"no '{plan.hospital_unit}' bed free; routed to general"
                    )
            if hosp is None:
                hospital_shortfall = NO_BED
            else:
                events.append(
                    (
                        "bed_reserved",
                        {
                            "incident_id": incident_id,
                            "hospital_id": hosp["id"],
                            "unit": hosp["unit"],
                        },
                    )
                )

        shortfall_texts = [str(s) for s in shortfalls]
        if hospital_shortfall:
            shortfall_texts.append(hospital_shortfall)
        targets = list(plan.notify)
        if shortfall_texts and "supervisor" not in targets:
            targets.append("supervisor")  # automatic escalation on any shortfall
        notifications = []
        for t in targets:
            msg = f"{incident.get('type', 'incident')} {incident_id}: rules {', '.join(plan.fired_rules)}"
            if shortfall_texts:
                msg += " | SHORTFALL: " + "; ".join(shortfall_texts)
            conn.execute(
                "INSERT INTO notifications (incident_id, target, message) VALUES (?,?,?)",
                (incident_id, t, msg),
            )
            notifications.append(f"{t}: {msg}")

        result = DispatchResult(
            incident_id,
            plan,
            assignments=tuple(assignments),
            hospital=hosp,
            shortfalls=tuple(shortfalls),
            escalated=escalated,
            notifications=tuple(notifications),
            hospital_shortfall=hospital_shortfall,
            queued=tuple(queued),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    _publish(bus, events)
    return result


def release_incident(
    db_path: str, incident_id: str, bus: EventBus | None = None
) -> ReleaseResult:
    """Close an incident: free its units and serve the pending queue with them.

    Returns
    -------
    ReleaseResult
        The freed units, the pending requests they served, and the
        incident's own pending requests that were cancelled.

    Raises
    ------
    UnknownIncident
        If no incident has this id.

    Notes
    -----
    Pre: none.
    Post: in one transaction - the incident's pending requests are removed;
    its units are available again and its assignments released; then the
    freed units serve the queue first come, first served (PendingQueue.serve).
    Releasing twice frees nothing the second time. Events are published
    after commit: unit_released, then unit_assigned + pending_served per
    unit handed on.
    """
    bus = bus or default_bus()
    events: list[tuple[str, dict]] = []
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        if (
            conn.execute(
                "SELECT 1 FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
            is None
        ):
            raise UnknownIncident(incident_id)
        queue = PendingQueue(conn)
        cancelled = queue.cancel_incident(incident_id)
        for c in cancelled:
            events.append(
                ("pending_cancelled", {"request_id": c.id, "incident_id": incident_id})
            )
        freed = [
            r["id"]
            for r in conn.execute(
                "SELECT id FROM resources WHERE incident_id = ? ORDER BY id",
                (incident_id,),
            ).fetchall()
        ]
        conn.execute(
            "UPDATE resources SET status='available', incident_id=NULL "
            "WHERE incident_id=?",
            (incident_id,),
        )
        conn.execute(
            "UPDATE assignments SET released=1 WHERE incident_id=?", (incident_id,)
        )
        for unit in freed:
            events.append(("unit_released", {"incident_id": incident_id, "unit": unit}))
        served = queue.serve(freed)
        for s in served:
            events.append(
                (
                    "unit_assigned",
                    {
                        "incident_id": s.incident_id,
                        "unit": s.resource_id,
                        "distance_km": s.distance_km,
                    },
                )
            )
            events.append(
                (
                    "pending_served",
                    {
                        "request_id": s.request_id,
                        "incident_id": s.incident_id,
                        "unit": s.resource_id,
                        "remaining": s.remaining,
                    },
                )
            )
        result = ReleaseResult(
            incident_id, tuple(freed), tuple(served), tuple(cancelled)
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    _publish(bus, events)
    return result


def discharge_patient(
    db_path: str, incident_id: str, bus: EventBus | None = None
) -> BedRelease | None:
    """Return the hospital bed reserved for an incident.

    Returns
    -------
    BedRelease or None
        The returned bed, or None if the incident has no bed that is still
        held (no ROUTE, no bed found, already discharged, or unknown id).

    Notes
    -----
    Pre: none.
    Post: in one transaction - the incident_hospital row is marked
    discharged and the hospital has one more free bed. A bed_released event
    is published after commit. Discharging does not serve the pending queue
    (beds are never queued).
    """
    bus = bus or default_bus()
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT hospital_id, unit FROM incident_hospital "
            "WHERE incident_id = ? AND discharged = 0",
            (incident_id,),
        ).fetchone()
        if row is None:
            conn.execute("COMMIT")
            return None
        conn.execute(
            "UPDATE incident_hospital SET discharged = 1 WHERE incident_id = ?",
            (incident_id,),
        )
        conn.execute(
            "UPDATE hospitals SET beds_available = beds_available + 1 WHERE id = ?",
            (row["hospital_id"],),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    bed = BedRelease(incident_id, row["hospital_id"], row["unit"])
    bus.publish(
        "bed_released",
        incident_id=incident_id,
        hospital_id=bed.hospital_id,
        unit=bed.unit,
    )
    return bed
