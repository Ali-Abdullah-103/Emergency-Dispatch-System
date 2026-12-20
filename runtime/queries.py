"""Read-only views of the dispatch database, for the CLI (and later the API).

Every function opens its own connection, reads, and closes it. None of them
writes.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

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


@dataclass(frozen=True)
class UnitDetails:
    """One unit of the fleet including its station coordinates.

    AF: unit `id` of `kind` with `capabilities`, stationed at `station`
        (`lat`, `lon`), is `status` and serves `incident_id` when assigned.
    RI: incident_id is not None iff status == "assigned".
    """

    id: str
    kind: str
    capabilities: tuple[str, ...]
    station: str
    lat: float
    lon: float
    status: str
    incident_id: str | None

    def __post_init__(self) -> None:
        if (self.incident_id is not None) != (self.status == "assigned"):
            raise ValueError("an incident id goes with status 'assigned' only")


@dataclass(frozen=True)
class HospitalStatus:
    """One hospital as it stands now.

    AF: hospital `id` named `name` at (`lat`, `lon`) offers specialist `units`
        and currently has `beds_available` free beds.
    RI: beds_available >= 0.
    """

    id: str
    name: str
    units: tuple[str, ...]
    lat: float
    lon: float
    beds_available: int


@dataclass(frozen=True)
class IncidentHospitalRecord:
    """The hospital bed booking tied to an incident.

    AF: `incident_id` reserved a `unit` bed at `hospital_id`; `discharged`
        indicates whether the bed has been returned.
    RI: none beyond field types.
    """

    hospital_id: str
    unit: str
    discharged: bool


@dataclass(frozen=True)
class IncidentRecord:
    """One dispatched incident with its active units and hospital booking.

    AF: incident `id` stored with facts `payload` at `created_at`;
        `assigned_units` are the units currently assigned to it; `hospital`
        describes the reserved bed if one was recorded.
    RI: payload is a read-only mapping.
    """

    id: str
    payload: Mapping[str, object]
    created_at: str
    assigned_units: tuple[str, ...]
    hospital: IncidentHospitalRecord | None


def _split_csv(raw: str) -> tuple[str, ...]:
    return tuple(item for item in raw.split(",") if item)


def fleet_details(db_path: str) -> list[UnitDetails]:
    """All units in seed order with station coordinates.

    Returns
    -------
    list[UnitDetails]
        Fleet rows in ``rowid`` order.

    Notes
    -----
    Pre: db_path was created by dsl.db.init_db.
    Post: database unchanged; connection closed.
    """
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id, kind, capabilities, station, lat, lon, status, incident_id "
            "FROM resources ORDER BY rowid"
        ).fetchall()
    finally:
        conn.close()
    return [
        UnitDetails(
            r["id"],
            r["kind"],
            _split_csv(r["capabilities"]),
            r["station"],
            float(r["lat"]),
            float(r["lon"]),
            r["status"],
            r["incident_id"],
        )
        for r in rows
    ]


def hospitals(db_path: str) -> list[HospitalStatus]:
    """All hospitals in seed order with current free-bed counts.

    Returns
    -------
    list[HospitalStatus]
        Hospital rows in ``rowid`` order.

    Notes
    -----
    Pre: db_path was created by dsl.db.init_db.
    Post: database unchanged; connection closed.
    """
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id, name, units, lat, lon, beds_available "
            "FROM hospitals ORDER BY rowid"
        ).fetchall()
    finally:
        conn.close()
    return [
        HospitalStatus(
            r["id"],
            r["name"],
            _split_csv(r["units"]),
            float(r["lat"]),
            float(r["lon"]),
            int(r["beds_available"]),
        )
        for r in rows
    ]


def incidents(db_path: str) -> list[IncidentRecord]:
    """All dispatched incidents in creation order with active units and bed status.

    Returns
    -------
    list[IncidentRecord]
        Incident rows ordered by ``rowid``.

    Notes
    -----
    Pre: db_path was created by dsl.db.init_db.
    Post: database unchanged; connection closed.
    """
    conn = connect(db_path)
    try:
        inc_rows = conn.execute(
            "SELECT id, payload, created_at FROM incidents ORDER BY rowid"
        ).fetchall()
        unit_rows = conn.execute(
            "SELECT incident_id, id FROM resources "
            "WHERE incident_id IS NOT NULL ORDER BY id"
        ).fetchall()
        hosp_rows = conn.execute(
            "SELECT incident_id, hospital_id, unit, discharged FROM incident_hospital"
        ).fetchall()
    finally:
        conn.close()

    by_incident: dict[str, list[str]] = {}
    for r in unit_rows:
        by_incident.setdefault(r["incident_id"], []).append(r["id"])

    hosp_by_incident: dict[str, IncidentHospitalRecord] = {
        r["incident_id"]: IncidentHospitalRecord(
            r["hospital_id"], r["unit"], bool(r["discharged"])
        )
        for r in hosp_rows
    }

    records: list[IncidentRecord] = []
    for r in inc_rows:
        parsed: dict[str, object] = json.loads(r["payload"])
        inc_id = r["id"]
        records.append(
            IncidentRecord(
                id=inc_id,
                payload=MappingProxyType(parsed),
                created_at=r["created_at"],
                assigned_units=tuple(by_incident.get(inc_id, ())),
                hospital=hosp_by_incident.get(inc_id),
            )
        )
    return records
