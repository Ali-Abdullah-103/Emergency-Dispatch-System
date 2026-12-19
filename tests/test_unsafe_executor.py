"""Tests for the deliberately racy executor (runtime/unsafe_executor.py, spec §6.8).

Partitions
----------
database guard : prepared temp DB (runs) · real DB with the unique index ·
                 temp DB not prepared (no marker) · marker but index present ·
                 path outside the temp folder (prepare and dispatch refuse)
single thread  : same units, hospital, shortfalls, queue as the safe executor
two threads    : sleep window wide enough that both read before either writes
                 -> the same unit claimed twice (deterministic reproduction)
events         : unit_assigned published for every claim, after the writes
safe executor  : untouched - same two-thread scenario on a normal DB, 0 doubles
"""

import os
import shutil
import tempfile
import threading
from pathlib import Path

import pytest

from dsl.db import connect, init_db
from dsl.engine import DispatchEngine
from dsl.executor import dispatch
from runtime.events import EventBus
from runtime.unsafe_executor import (
    UnsafeDatabaseRefused,
    prepare_unsafe_db,
    unsafe_dispatch,
)

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"
PROGRAM = DispatchEngine.from_file(RULES, ":memory:").program
CARDIAC = {"type": "medical", "condition": "cardiac", "lat": 33.7100, "lon": 73.0550}


@pytest.fixture
def unsafe_db(tmp_path: Path) -> str:
    path = str(tmp_path / "race.db")
    init_db(path)
    prepare_unsafe_db(path)
    return path


def rows(db: str, sql: str) -> list[tuple]:
    conn = connect(db)
    try:
        return [tuple(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


# ---------------- guard ----------------


def test_refuses_the_real_database_with_its_unique_index(tmp_path: Path) -> None:
    db = str(tmp_path / "real.db")
    init_db(db)
    with pytest.raises(UnsafeDatabaseRefused, match="not prepared"):
        unsafe_dispatch(db, PROGRAM, CARDIAC)
    assert rows(db, "SELECT COUNT(*) FROM incidents") == [(0,)]


def test_refuses_when_the_index_is_back(unsafe_db: str) -> None:
    conn = connect(unsafe_db)
    conn.execute(
        "CREATE UNIQUE INDEX one_active_assignment ON assignments(resource_id) "
        "WHERE released = 0"
    )
    conn.close()
    with pytest.raises(UnsafeDatabaseRefused, match="unique index"):
        unsafe_dispatch(unsafe_db, PROGRAM, CARDIAC)


def test_refuses_paths_outside_the_temp_folder(tmp_path: Path, monkeypatch) -> None:
    db = str(tmp_path / "x.db")
    init_db(db)
    elsewhere = tmp_path / "not-temp"
    elsewhere.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(elsewhere))
    with pytest.raises(UnsafeDatabaseRefused, match="temporary"):
        prepare_unsafe_db(db)
    assert rows(db, "SELECT name FROM sqlite_master WHERE name='one_active_assignment'")


def test_refuses_dispatch_outside_the_temp_folder(unsafe_db: str, monkeypatch) -> None:
    other = tempfile.mkdtemp(prefix="edl-not-here-")
    try:
        monkeypatch.setattr(tempfile, "gettempdir", lambda: other)
        with pytest.raises(UnsafeDatabaseRefused, match="temporary"):
            unsafe_dispatch(unsafe_db, PROGRAM, CARDIAC)
    finally:
        shutil.rmtree(other)


def test_prepare_drops_only_the_index(unsafe_db: str) -> None:
    names = {r[0] for r in rows(unsafe_db, "SELECT name FROM sqlite_master")}
    assert "one_active_assignment" not in names
    assert {
        "resources",
        "assignments",
        "pending_requests",
        "incident_hospital",
    } <= names


# ---------------- single thread: same logic as the safe executor ----------------


@pytest.mark.parametrize(
    "incident",
    [
        CARDIAC,
        {"type": "accident", "injured": 12, "lat": 33.69, "lon": 73.05},
        {"type": "crime", "armed": True, "lat": 33.60, "lon": 73.05},
        {
            "type": "fire",
            "building": "residential",
            "floors": 3,
            "lat": 33.70,
            "lon": 73.06,
        },
    ],
)
def test_single_thread_matches_the_safe_executor(
    incident: dict, unsafe_db: str, tmp_path: Path
) -> None:
    safe_db = str(tmp_path / "safe.db")
    init_db(safe_db)
    for _ in range(3):  # third call runs out of some units -> shortfalls, queue
        safe = dispatch(safe_db, PROGRAM, incident, bus=EventBus())
        unsafe = unsafe_dispatch(unsafe_db, PROGRAM, incident, bus=EventBus())
        assert unsafe.incident_id == safe.incident_id
        assert unsafe.assignments == safe.assignments
        assert unsafe.hospital == safe.hospital
        assert unsafe.shortfalls == safe.shortfalls
        assert unsafe.hospital_shortfall == safe.hospital_shortfall
        assert unsafe.escalated == safe.escalated
        assert unsafe.notifications == safe.notifications
        assert [(q.kind, q.count_remaining) for q in unsafe.queued] == [
            (q.kind, q.count_remaining) for q in safe.queued
        ]


def test_events_published_for_every_claim(unsafe_db: str) -> None:
    bus = EventBus()
    sub = bus.subscribe()
    res = unsafe_dispatch(unsafe_db, PROGRAM, CARDIAC, bus=bus)
    events = sub.drain()
    assert [e.kind for e in events] == ["unit_assigned", "bed_reserved"]
    assert events[0].data["unit"] == res.assignments[0].resource_id


# ---------------- two threads: the race ----------------


def race_two(db: str, run) -> list:
    barrier = threading.Barrier(2)
    results: list = [None, None]

    def worker(i: int) -> None:
        barrier.wait()
        results[i] = run()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_two_threads_claim_the_same_unit(unsafe_db: str) -> None:
    a, b = race_two(
        unsafe_db, lambda: unsafe_dispatch(unsafe_db, PROGRAM, CARDIAC, sleep_s=0.2)
    )
    assert a.assignments[0].resource_id == b.assignments[0].resource_id == "AMB-03"
    assert a.incident_id != b.incident_id
    active = rows(
        unsafe_db,
        "SELECT incident_id FROM assignments WHERE resource_id='AMB-03' AND released=0",
    )
    assert sorted(r[0] for r in active) == sorted([a.incident_id, b.incident_id])


def test_safe_executor_is_untouched_by_the_same_scenario(tmp_path: Path) -> None:
    db = str(tmp_path / "safe.db")
    init_db(db)
    a, b = race_two(db, lambda: dispatch(db, PROGRAM, CARDIAC, bus=EventBus()))
    assert a.assignments[0].resource_id != b.assignments[0].resource_id
    assert (
        rows(
            db,
            "SELECT resource_id FROM assignments WHERE released=0 "
            "GROUP BY resource_id HAVING COUNT(*) > 1",
        )
        == []
    )
    assert os.path.exists(db)
