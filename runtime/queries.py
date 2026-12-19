"""Read-only views of the dispatch database, for the CLI (and later the API).

Every function opens its own connection, reads, and closes it. None of them
writes.
"""

from __future__ import annotations

from dataclasses import dataclass

from dsl.db import connect
from runtime.pending import PendingQueue, PendingRequest


@dataclass(frozen=True)
class UnitStatus:
    """One unit of the fleet as it stands now.

    AF: unit `id` of `kind` with `capabilities`, based at `station`, is
        `status`, and serves `incident_id` when assigned.
    RI: incident_id is not None iff status == "assigned".
    """

    id: str
    kind: str
    capabilities: tuple[str, ...]
    station: str
    status: str
    incident_id: str | None

    def __post_init__(self) -> None:
        if (self.incident_id is not None) != (self.status == "assigned"):
            raise ValueError("an incident id goes with status 'assigned' only")


def fleet(db_path: str) -> list[UnitStatus]:
    """All units in seed order (rowid).

    Notes
    -----
    Pre: db_path was created by dsl.db.init_db. Post: database unchanged.
    """
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id, kind, capabilities, station, status, incident_id "
            "FROM resources ORDER BY rowid"
        ).fetchall()
    finally:
        conn.close()
    return [
        UnitStatus(
            r["id"],
            r["kind"],
            tuple(c for c in r["capabilities"].split(",") if c),
            r["station"],
            r["status"],
            r["incident_id"],
        )
        for r in rows
    ]


def pending(db_path: str) -> list[PendingRequest]:
    """Waiting unit requests, oldest first (the FCFS order they are served in)."""
    conn = connect(db_path)
    try:
        return PendingQueue(conn).requests()
    finally:
        conn.close()


def incident_exists(db_path: str, incident_id: str) -> bool:
    """True iff an incident with this id was dispatched."""
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT 1 FROM incidents WHERE id = ?", (incident_id,)
        ).fetchone()
    finally:
        conn.close()
    return row is not None
