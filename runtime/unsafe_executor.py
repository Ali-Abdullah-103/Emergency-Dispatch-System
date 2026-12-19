"""A deliberately racy executor, for the race lab only (spec §6.8).

`unsafe_dispatch` follows the same steps as `dsl.executor.dispatch`, but
without the two application-level safety layers:

* no write transaction: every statement commits on its own;
* select-then-update: it reads the nearest available units, optionally
  sleeps (`sleep_s`, to widen the race window), then claims them with an
  UPDATE that does not check that they are still available.

Two threads can therefore read the same available unit and both claim it.
The third layer, the partial unique index `one_active_assignment`, would
stop that, so the race can only show on a database without it.

Guard: `prepare_unsafe_db` drops the index and marks the database
(PRAGMA user_version), and both functions refuse any database outside the
system temporary folder. `unsafe_dispatch` also refuses a database that is not
marked or still has the index. The real executor and the real database are
never touched by this module.
"""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import time
from typing import Any

from dsl.ast_nodes import Program
from dsl.db import connect
from dsl.executor import NO_BED, Assignment, DispatchResult, Shortfall
from dsl.interpreter import plan_for
from runtime.events import EventBus, default_bus
from runtime.pending import PendingQueue, PendingRequest

UNSAFE_DB_MARK = 0x52414345  # "RACE"
UNIQUE_INDEX = "one_active_assignment"


class UnsafeDatabaseRefused(RuntimeError):
    """The database is not a prepared temporary race-lab database."""


def _require_temporary(db_path: str) -> None:
    temp = os.path.normcase(os.path.realpath(tempfile.gettempdir()))
    path = os.path.normcase(os.path.realpath(db_path))
    if os.path.commonpath([temp, path]) != temp:
        raise UnsafeDatabaseRefused(
            f"{db_path} is not in the temporary folder {temp}; "
            "the unsafe executor runs only on temporary race-lab databases"
        )


def _has_unique_index(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (UNIQUE_INDEX,)
    ).fetchone()
    return row is not None


def prepare_unsafe_db(db_path: str) -> None:
    """Turn a temporary database made by `init_db` into a race-lab database.

    Raises
    ------
    UnsafeDatabaseRefused
        If db_path is not inside the system temporary folder.

    Notes
    -----
    Pre: db_path was created by dsl.db.init_db.
    Post: the partial unique index is gone and the database carries the
    race-lab mark; nothing else changed.
    """
    _require_temporary(db_path)
    conn = connect(db_path)
    try:
        conn.execute(f"DROP INDEX IF EXISTS {UNIQUE_INDEX}")
        conn.execute(f"PRAGMA user_version = {UNSAFE_DB_MARK}")
    finally:
        conn.close()


def _check_unsafe_db(conn: sqlite3.Connection, db_path: str) -> None:
    _require_temporary(db_path)
    if conn.execute("PRAGMA user_version").fetchone()[0] != UNSAFE_DB_MARK:
        raise UnsafeDatabaseRefused(
            f"{db_path} was not prepared with prepare_unsafe_db"
        )
    if _has_unique_index(conn):
        raise UnsafeDatabaseRefused(
            f"{db_path} still has the unique index {UNIQUE_INDEX}"
        )


def _read_candidates(
    conn: sqlite3.Connection,
    kind: str,
    capability: str | None,
    count: int,
    lat: float,
    lon: float,
    radius_km: float,
) -> list[sqlite3.Row]:
    params: list[object] = [lat, lon, kind]
    cap_clause = ""
    if capability:
        cap_clause = "AND capabilities LIKE ?"
        params.append(f"%,{capability},%")
    params += [radius_km, count]
    return conn.execute(
        f"""
        SELECT id, station, distance_km(?, ?, lat, lon) AS d FROM resources
        WHERE status = 'available' AND kind = ? {cap_clause} AND d <= ?
        ORDER BY d, id LIMIT ?
        """,
        params,
    ).fetchall()


def _claim(
    conn: sqlite3.Connection,
    incident_id: str,
    kind: str,
    capability: str | None,
    candidates: list[sqlite3.Row],
) -> list[Assignment]:
    taken = []
    for row in candidates:
        # UNSAFE: no "AND status='available'" - the read may be stale
        conn.execute(
            "UPDATE resources SET status='assigned', incident_id=? WHERE id=?",
            (incident_id, row["id"]),
        )
        conn.execute(
            "INSERT INTO assignments (incident_id, resource_id, distance_km) "
            "VALUES (?,?,?)",
            (incident_id, row["id"], row["d"]),
        )
        taken.append(Assignment(row["id"], kind, capability, row["station"], row["d"]))
    return taken


def _reserve_hospital(
    conn: sqlite3.Connection,
    incident_id: str,
    unit: str | None,
    lat: float,
    lon: float,
) -> dict[str, Any] | None:
    params: list[object] = [lat, lon]
    unit_clause = ""
    if unit:
        unit_clause = "AND units LIKE ?"
        params.append(f"%,{unit},%")
    row = conn.execute(
        f"""
        SELECT id, name, distance_km(?, ?, lat, lon) AS d FROM hospitals
        WHERE beds_available > 0 {unit_clause} ORDER BY d, id LIMIT 1
        """,
        params,
    ).fetchone()
    if row is None:
        return None
    # UNSAFE: no "AND beds_available > 0"
    conn.execute(
        "UPDATE hospitals SET beds_available = beds_available - 1 WHERE id=?",
        (row["id"],),
    )
    conn.execute(
        "INSERT INTO incident_hospital (incident_id, hospital_id, unit) VALUES (?,?,?)",
        (incident_id, row["id"], unit or "general"),
    )
    return {
        "id": row["id"],
        "name": row["name"],
        "distance_km": row["d"],
        "unit": unit or "general",
    }


def unsafe_dispatch(
    db_path: str,
    program: Program,
    incident: dict[str, object],
    bus: EventBus | None = None,
    sleep_s: float = 0.0,
) -> DispatchResult:
    """Dispatch like `dsl.executor.dispatch`, but racily (race lab only).

    Parameters
    ----------
    db_path : str
        A database prepared with `prepare_unsafe_db`.
    program : Program
        Validated rule set.
    incident : dict
        Incident facts with lat and lon.
    bus : EventBus, optional
        Receives unit_assigned, pending_enqueued and bed_reserved events.
    sleep_s : float
        Pause between reading candidate units and claiming them.

    Returns
    -------
    DispatchResult
        What this call believes it did. Under concurrency another call may
        believe it got the same unit: that is the race being demonstrated.

    Raises
    ------
    UnsafeDatabaseRefused
        If the database is not a prepared temporary race-lab database.

    Notes
    -----
    Pre: db_path prepared with prepare_unsafe_db; incident has lat, lon.
    Post: single-threaded, the same units, bed, shortfalls, queue and
    notifications as dispatch(). Concurrently, no guarantee at all.
    """
    plan = plan_for(program, incident)
    bus = bus or default_bus()
    events: list[tuple[str, dict[str, object]]] = []
    conn = connect(db_path)
    try:
        _check_unsafe_db(conn, db_path)
        # one statement, so ids stay unique: the only race left is the unit claim
        cur = conn.execute(
            "INSERT INTO incidents (id, payload) "
            "SELECT printf('INC-%04d', COUNT(*) + 1), ? FROM incidents",
            (json.dumps(incident),),
        )
        incident_id = conn.execute(
            "SELECT id FROM incidents WHERE rowid = ?", (cur.lastrowid,)
        ).fetchone()[0]
        lat, lon = float(incident["lat"]), float(incident["lon"])  # type: ignore[arg-type]
        queue = PendingQueue(conn)
        queue_radius = plan.fallback_km or plan.radius_km

        assignments: list[Assignment] = []
        shortfalls: list[Shortfall] = []
        queued: list[PendingRequest] = []
        escalated = False
        for (kind, cap), count in plan.requests.items():
            candidates = _read_candidates(
                conn, kind, cap, count, lat, lon, plan.radius_km
            )
            if sleep_s > 0:
                time.sleep(sleep_s)  # the race window
            got = _claim(conn, incident_id, kind, cap, candidates)
            if len(got) < count and plan.fallback_km:
                escalated = True
                more = [
                    r
                    for r in _read_candidates(
                        conn, kind, cap, count, lat, lon, plan.fallback_km
                    )
                    if r["id"] not in {a.resource_id for a in got}
                ][: count - len(got)]
                if sleep_s > 0:
                    time.sleep(sleep_s)
                got += _claim(conn, incident_id, kind, cap, more)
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
            if hosp is None and plan.hospital_unit:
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

        texts = [str(s) for s in shortfalls]
        if hospital_shortfall:
            texts.append(hospital_shortfall)
        targets = list(plan.notify)
        if texts and "supervisor" not in targets:
            targets.append("supervisor")
        notifications = []
        for t in targets:
            msg = (
                f"{incident.get('type', 'incident')} {incident_id}: "
                f"rules {', '.join(plan.fired_rules)}"
            )
            if texts:
                msg += " | SHORTFALL: " + "; ".join(texts)
            conn.execute(
                "INSERT INTO notifications (incident_id, target, message) "
                "VALUES (?,?,?)",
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
    finally:
        conn.close()
    for kind_, data in events:
        bus.publish(kind_, **data)
    return result
