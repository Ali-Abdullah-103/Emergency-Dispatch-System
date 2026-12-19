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
"""

import json
from dataclasses import dataclass, field

from .ast_nodes import Program
from .interpreter import plan_for, DispatchPlan
from .db import connect


def _new_incident_id(conn):
    # called inside BEGIN IMMEDIATE, so the count cannot change underneath us
    n = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
    return f"INC-{n + 1:04d}"


@dataclass
class Assignment:
    resource_id: str
    kind: str
    capability: str | None
    station: str
    distance_km: float


@dataclass
class DispatchResult:
    incident_id: str
    plan: DispatchPlan
    assignments: list[Assignment] = field(default_factory=list)
    hospital: dict | None = None
    shortfalls: list[str] = field(default_factory=list)
    escalated: bool = False
    notifications: list[str] = field(default_factory=list)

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
        for s in self.shortfalls:
            lines.append(f"  SHORTFALL   : {s}")
        for n in self.notifications:
            lines.append(f"  notify      : {n}")
        return "\n".join(lines)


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


def _reserve_hospital(conn, unit, lat, lon):
    params = [lat, lon]
    unit_clause = ""
    if unit:
        unit_clause = "AND units LIKE ?"
        params.append(f"%,{unit},%")
    rows = conn.execute(
        f"""
        SELECT id, name, distance_km(?, ?, lat, lon) AS d FROM hospitals
        WHERE beds_available > 0 {unit_clause}
        ORDER BY d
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
            return {
                "id": row["id"],
                "name": row["name"],
                "distance_km": row["d"],
                "unit": unit or "general",
            }
    return None


def dispatch(db_path: str, program: Program, incident: dict) -> DispatchResult:
    plan = plan_for(program, incident)
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        incident_id = _new_incident_id(conn)
        conn.execute(
            "INSERT INTO incidents (id, payload) VALUES (?, ?)",
            (incident_id, json.dumps(incident)),
        )
        result = DispatchResult(incident_id, plan)
        lat, lon = incident["lat"], incident["lon"]

        for (kind, cap), count in plan.requests.items():
            got = _try_assign(
                conn, incident_id, kind, cap, count, lat, lon, plan.radius_km
            )
            if len(got) < count and plan.fallback_km:
                result.escalated = True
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
            result.assignments.extend(got)
            if len(got) < count:
                label = f"{kind}" + (f' WITH "{cap}"' if cap else "")
                result.shortfalls.append(f"needed {count} {label}, assigned {len(got)}")

        if plan.route_needed:
            hosp = _reserve_hospital(conn, plan.hospital_unit, lat, lon)
            if hosp is None and plan.hospital_unit:  # specialist full -> any hospital
                hosp = _reserve_hospital(conn, None, lat, lon)
                if hosp:
                    result.shortfalls.append(
                        f"no '{plan.hospital_unit}' bed free; routed to general"
                    )
            if hosp is None:
                result.shortfalls.append("no hospital bed available")
            result.hospital = hosp

        targets = list(plan.notify)
        if result.shortfalls and "supervisor" not in targets:
            targets.append("supervisor")  # automatic escalation on any shortfall
        for t in targets:
            msg = f"{incident.get('type', 'incident')} {incident_id}: rules {', '.join(plan.fired_rules)}"
            if result.shortfalls:
                msg += " | SHORTFALL: " + "; ".join(result.shortfalls)
            conn.execute(
                "INSERT INTO notifications (incident_id, target, message) VALUES (?,?,?)",
                (incident_id, t, msg),
            )
            result.notifications.append(f"{t}: {msg}")

        conn.execute("COMMIT")
        return result
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def release_incident(db_path: str, incident_id: str) -> int:
    """Close an incident: free its units so they can be dispatched again."""
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        n = conn.execute(
            "UPDATE resources SET status='available', incident_id=NULL "
            "WHERE incident_id=?",
            (incident_id,),
        ).rowcount
        conn.execute(
            "UPDATE assignments SET released=1 WHERE incident_id=?", (incident_id,)
        )
        conn.execute("COMMIT")
        return n
    finally:
        conn.close()
