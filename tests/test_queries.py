"""Tests for the read-only status queries (runtime/queries.py) and dsl.db.reset_db.

Partitions
----------
fleet           : fresh (all available, seed order) · after dispatch (assigned,
                  incident id) · capabilities shown without the stored commas
fleet_details   : includes station coordinates and capabilities
hospitals       : seed order · beds decrease after routed dispatch
incidents       : empty · payload, assigned units, hospital record after dispatch
pending         : empty · one request · FCFS order
incident_exists : known · unknown
reset_db        : missing file (created) · used database (re-seeded, old
                  incidents gone) · WAL side files removed
"""

from pathlib import Path

import pytest

from dsl.db import HOSPITALS, RESOURCES, init_db, reset_db
from dsl.engine import DispatchEngine
from runtime.events import EventBus
from runtime.queries import (
    UnitStatus,
    fleet,
    fleet_details,
    hospitals,
    incident_exists,
    incidents,
    pending,
)

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"
HEART = {"type": "medical", "condition": "cardiac", "lat": 33.7100, "lon": 73.0550}


@pytest.fixture
def db(tmp_path: Path) -> str:
    path = str(tmp_path / "q.db")
    init_db(path)
    return path


@pytest.fixture
def engine(db: str) -> DispatchEngine:
    return DispatchEngine.from_file(RULES, db, bus=EventBus())


def test_fresh_fleet(db: str) -> None:
    units = fleet(db)
    assert [u.id for u in units] == [r[0] for r in RESOURCES]
    assert all(u.status == "available" and u.incident_id is None for u in units)
    assert units[12] == UnitStatus(
        "FT-01", "fire_truck", ("ladder", "rescue"), "F-6", "available", None
    )


def test_fleet_after_dispatch(engine: DispatchEngine, db: str) -> None:
    res = engine.handle(HEART)
    amb = next(u for u in fleet(db) if u.id == "AMB-03")
    assert (amb.status, amb.incident_id) == ("assigned", res.incident_id)


def test_pending_fcfs(engine: DispatchEngine, db: str) -> None:
    assert pending(db) == []
    ids = [engine.handle(HEART).incident_id for _ in range(6)]
    assert [p.incident_id for p in pending(db)] == ids[4:]


def test_incident_exists(engine: DispatchEngine, db: str) -> None:
    res = engine.handle(HEART)
    assert incident_exists(db, res.incident_id)
    assert not incident_exists(db, "INC-9999")


def test_reset_creates_a_missing_database(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    reset_db(str(path))
    assert path.exists() and len(fleet(str(path))) == len(RESOURCES)


def test_reset_reseeds_a_used_database(engine: DispatchEngine, db: str) -> None:
    for _ in range(6):
        engine.handle(HEART)
    reset_db(db)
    assert all(u.status == "available" for u in fleet(db))
    assert pending(db) == [] and not incident_exists(db, "INC-0001")
    for side in ("-wal", "-shm"):
        assert not Path(db + side).exists()


def test_fleet_details_includes_coordinates(db: str) -> None:
    units = fleet_details(db)
    assert len(units) == len(RESOURCES)
    assert units[0].id == "AMB-01"
    assert units[0].lat == pytest.approx(33.7294)
    assert units[0].lon == pytest.approx(73.0750)
    assert units[12].capabilities == ("ladder", "rescue")


def test_hospitals_and_incidents_after_dispatch(
    engine: DispatchEngine, db: str
) -> None:
    assert len(hospitals(db)) == len(HOSPITALS)
    assert incidents(db) == []

    pims0 = next(h for h in hospitals(db) if h.id == "H-PIMS")
    res = engine.handle(HEART)
    pims1 = next(h for h in hospitals(db) if h.id == "H-PIMS")
    assert pims1.beds_available == pims0.beds_available - 1

    recs = incidents(db)
    assert len(recs) == 1
    assert recs[0].id == res.incident_id
    assert "AMB-03" in recs[0].assigned_units
    assert recs[0].payload["condition"] == "cardiac"
    assert recs[0].hospital is not None
    assert recs[0].hospital.hospital_id == "H-PIMS"
    assert recs[0].hospital.discharged is False
