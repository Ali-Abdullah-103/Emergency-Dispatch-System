"""Dispatch lifecycle after M4: shortfall -> pending queue -> release serves it FCFS,
hospital beds recorded and discharged, events published, immutable plan/result.

Partitions
----------
units         : request filled · unit shortfall (queued with the fallback radius,
                else the WITHIN radius)
hospital      : no route · specialist bed · specialist full -> general (hospital
                shortfall) · no bed at all (hospital shortfall, not queued) ·
                two hospitals at equal distance (lowest id)
release       : unknown incident · incident whose units serve older requests FCFS
                (oldest wins although a newer one is closer) · incident with its own
                pending requests (cancelled) · second release (nothing left)
discharge     : reserved bed · twice · incident without a bed · unknown incident
events        : dispatch · shortfall · release · discharge · rolled-back dispatch
                (nothing published, nothing written)
plan / result : frozen · each rep-invariant clause violated
concurrency   : dispatchers and releasers at once -> invariants hold
"""

import random
import threading
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from types import MappingProxyType

import pytest

from dsl.db import STATIONS, connect, init_db
from dsl.engine import DispatchEngine
from dsl.executor import (
    Assignment,
    DispatchResult,
    Shortfall,
    UnknownIncident,
    discharge_patient,
    release_incident,
)
from dsl.interpreter import DispatchPlan
from runtime.events import EventBus
from runtime.pending import PendingQueue

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"
BLUE = {"lat": STATIONS["Blue Area"][0], "lon": STATIONS["Blue Area"][1]}
SADDAR = {"lat": STATIONS["Saddar RWP"][0], "lon": STATIONS["Saddar RWP"][1]}
CARDIAC = {"type": "medical", "condition": "cardiac"}


@pytest.fixture
def db(tmp_path: Path) -> str:
    path = str(tmp_path / "life.db")
    init_db(path)
    return path


@pytest.fixture
def bus() -> EventBus:
    return EventBus()


@pytest.fixture
def engine(db: str, bus: EventBus) -> DispatchEngine:
    return DispatchEngine.from_file(RULES, db, bus=bus)


def sql(db: str, query: str, *params: object) -> list[tuple]:
    conn = connect(db)
    try:
        return [tuple(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()


def pending(db: str) -> list[tuple]:
    return sql(
        db,
        "SELECT incident_id, kind, capability, count_remaining, max_radius_km "
        "FROM pending_requests ORDER BY created_at, id",
    )


# ---------------- unit shortfalls are queued ----------------


def test_unit_shortfall_is_queued_with_the_fallback_radius(
    engine: DispatchEngine, db: str
) -> None:
    # ALS ambulances within cardiac_arrest's FALLBACK 20 km of Blue Area: 4 of 5
    results = [engine.handle({**CARDIAC, **BLUE}) for _ in range(5)]
    assert [r.assignments[0].resource_id for r in results[:4]] == [
        "AMB-03",
        "AMB-01",
        "AMB-06",
        "AMB-09",
    ]
    last = results[4]
    assert last.assignments == () and last.shortfalls == (
        Shortfall("ambulance", "ALS", requested=1, assigned=0),
    )
    assert str(last.shortfalls[0]) == 'needed 1 ambulance WITH "ALS", assigned 0'
    assert [
        (q.incident_id, q.count_remaining, q.max_radius_km) for q in last.queued
    ] == [(last.incident_id, 1, 20.0)]
    assert pending(db) == [(last.incident_id, "ambulance", "ALS", 1, 20.0)]
    assert any(n.startswith("supervisor:") for n in last.notifications)


def test_queued_radius_is_within_when_no_fallback(
    engine: DispatchEngine, db: str
) -> None:
    # unarmed_crime: 1 patrol car WITHIN 10 km, no FALLBACK
    conn = connect(db)
    conn.execute(
        "UPDATE resources SET status='out_of_service' WHERE kind='police_unit'"
    )
    conn.close()
    res = engine.handle({"type": "crime", "armed": False, **BLUE})
    assert [(q.kind, q.capability, q.max_radius_km) for q in res.queued] == [
        ("police_unit", "patrol", 10.0)
    ]


# ---------------- release serves the queue FCFS ----------------


def test_release_serves_oldest_request_first(engine: DispatchEngine, db: str) -> None:
    inc = [engine.handle({**CARDIAC, **BLUE}) for _ in range(4)]  # AMB-03,01,06,09
    waiting_blue = engine.handle({**CARDIAC, **BLUE})  # queued (older)
    engine.handle({**CARDIAC, **SADDAR})  # takes AMB-12 (Bahria, ~10 km)
    waiting_saddar = engine.handle({**CARDIAC, **SADDAR})  # queued (newer)
    assert len(pending(db)) == 2

    # AMB-09 is stationed at Saddar: 0 km from the newer request, ~12.6 km from the
    # older one. FCFS: the older request gets it.
    rel = engine.release(inc[3].incident_id)
    assert rel.released == ("AMB-09",)
    assert [(s.incident_id, s.resource_id) for s in rel.served] == [
        (waiting_blue.incident_id, "AMB-09")
    ]
    assert pending(db) == [(waiting_saddar.incident_id, "ambulance", "ALS", 1, 20.0)]

    rel = engine.release(inc[1].incident_id)  # AMB-01 (F-6), ~14.9 km from Saddar
    assert [(s.incident_id, s.resource_id) for s in rel.served] == [
        (waiting_saddar.incident_id, "AMB-01")
    ]
    assert pending(db) == []
    assert sql(
        db,
        "SELECT incident_id FROM resources WHERE id IN ('AMB-09','AMB-01') "
        "ORDER BY id",
    ) == [(waiting_saddar.incident_id,), (waiting_blue.incident_id,)]


def test_release_cancels_the_incidents_own_pending_requests(
    engine: DispatchEngine, db: str
) -> None:
    for _ in range(4):
        engine.handle({**CARDIAC, **BLUE})
    waiting = engine.handle({**CARDIAC, **BLUE})
    rel = engine.release(waiting.incident_id)
    assert rel.released == () and rel.served == ()
    assert [c.incident_id for c in rel.cancelled] == [waiting.incident_id]
    assert pending(db) == []


def test_release_twice_and_unknown(engine: DispatchEngine) -> None:
    res = engine.handle({**CARDIAC, **BLUE})
    assert engine.release(res.incident_id).released == ("AMB-03",)
    assert engine.release(res.incident_id).released == ()
    with pytest.raises(UnknownIncident):
        engine.release("INC-9999")


def test_released_unit_not_needed_by_queue_stays_available(
    engine: DispatchEngine, db: str
) -> None:
    res = engine.handle({**CARDIAC, **BLUE})
    rel = release_incident(db, res.incident_id)
    assert rel.served == ()
    assert sql(db, "SELECT status FROM resources WHERE id='AMB-03'") == [("available",)]


# ---------------- hospital beds ----------------


def test_bed_is_recorded_and_discharged(engine: DispatchEngine, db: str) -> None:
    res = engine.handle({**CARDIAC, **BLUE})
    assert res.hospital is not None and res.hospital["id"] == "H-PIMS"
    assert sql(
        db,
        "SELECT hospital_id, unit, discharged FROM incident_hospital "
        "WHERE incident_id=?",
        res.incident_id,
    ) == [("H-PIMS", "cardiac", 0)]
    beds = sql(db, "SELECT beds_available FROM hospitals WHERE id='H-PIMS'")[0][0]
    bed = engine.discharge(res.incident_id)
    assert bed is not None and (bed.hospital_id, bed.unit) == ("H-PIMS", "cardiac")
    assert (
        sql(db, "SELECT beds_available FROM hospitals WHERE id='H-PIMS'")[0][0]
        == beds + 1
    )
    assert engine.discharge(res.incident_id) is None  # already discharged
    assert sql(db, "SELECT discharged FROM incident_hospital") == [(1,)]


def test_discharge_without_bed_or_unknown(engine: DispatchEngine, db: str) -> None:
    res = engine.handle({"type": "crime", "armed": False, **BLUE})  # no ROUTE
    assert res.hospital is None and discharge_patient(db, res.incident_id) is None
    assert discharge_patient(db, "INC-9999") is None


def test_no_bed_is_a_hospital_shortfall_not_queued(
    engine: DispatchEngine, db: str
) -> None:
    conn = connect(db)
    conn.execute("UPDATE hospitals SET beds_available = 0")
    conn.close()
    res = engine.handle({**CARDIAC, **BLUE})
    assert res.hospital is None
    assert res.hospital_shortfall == "no hospital bed available"
    assert res.shortfalls == () and res.queued == () and pending(db) == []
    assert [a.resource_id for a in res.assignments] == ["AMB-03"]
    supervisor = [n for n in res.notifications if n.startswith("supervisor:")]
    assert supervisor and "no hospital bed available" in supervisor[0]


def test_specialist_full_routes_to_general(engine: DispatchEngine, db: str) -> None:
    conn = connect(db)
    conn.execute(
        "UPDATE hospitals SET beds_available = 0 WHERE units LIKE '%,cardiac,%'"
    )
    conn.close()
    res = engine.handle({**CARDIAC, **BLUE})
    assert res.hospital is not None and res.hospital["unit"] == "general"
    assert res.hospital_shortfall == "no 'cardiac' bed free; routed to general"
    assert pending(db) == []
    assert sql(db, "SELECT unit FROM incident_hospital") == [("general",)]


def test_hospitals_at_equal_distance_lowest_id_wins(
    engine: DispatchEngine, db: str
) -> None:
    lat, lon = 33.6000, 73.2000  # far from every seeded hospital
    conn = connect(db)
    conn.execute(
        "INSERT INTO hospitals VALUES ('H-ZZZ','Zeta',',general,',?,?,5)", (lat, lon)
    )
    conn.execute(
        "INSERT INTO hospitals VALUES ('H-AAA','Alpha',',general,',?,?,5)", (lat, lon)
    )
    conn.close()
    res = engine.handle({"type": "medical", "severity": "low", "lat": lat, "lon": lon})
    assert res.hospital is not None and res.hospital["id"] == "H-AAA"


# ---------------- events ----------------


def kinds(bus_sub) -> list[str]:
    return [e.kind for e in bus_sub.drain()]


def test_events_for_the_whole_lifecycle(engine: DispatchEngine, bus: EventBus) -> None:
    sub = bus.subscribe()
    first = engine.handle({**CARDIAC, **BLUE})
    assert kinds(sub) == ["unit_assigned", "bed_reserved"]
    for _ in range(3):
        engine.handle({**CARDIAC, **BLUE})
    sub.drain()
    waiting = engine.handle({**CARDIAC, **BLUE})
    events = sub.drain()
    assert [e.kind for e in events] == ["pending_enqueued", "bed_reserved"]
    assert events[0].data["incident_id"] == waiting.incident_id
    engine.release(first.incident_id)
    events = sub.drain()
    assert [e.kind for e in events] == [
        "unit_released",
        "unit_assigned",
        "pending_served",
    ]
    assert events[1].data == {
        "incident_id": waiting.incident_id,
        "unit": "AMB-03",
        "distance_km": events[1].data["distance_km"],
    }
    engine.discharge(first.incident_id)
    assert kinds(sub) == ["bed_released"]
    engine.release(waiting.incident_id)
    assert kinds(sub) == ["unit_released"]


def test_rolled_back_dispatch_writes_and_publishes_nothing(
    engine: DispatchEngine, db: str, bus: EventBus, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(4):
        engine.handle({**CARDIAC, **BLUE})
    sub = bus.subscribe()
    before = sql(db, "SELECT id, status, incident_id FROM resources ORDER BY id")

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(PendingQueue, "enqueue", boom)
    with pytest.raises(RuntimeError, match="disk full"):
        engine.handle({**CARDIAC, **BLUE})  # needs the queue -> fails mid-transaction
    assert (
        sql(db, "SELECT id, status, incident_id FROM resources ORDER BY id") == before
    )
    assert sql(db, "SELECT COUNT(*) FROM incidents") == [(4,)]
    assert sub.drain() == []


# ---------------- frozen plan and result ----------------


def test_plan_is_frozen(engine: DispatchEngine) -> None:
    plan = engine.handle({**CARDIAC, **BLUE}).plan
    assert plan.fired_rules == ("cardiac_arrest",)
    with pytest.raises(FrozenInstanceError):
        plan.radius_km = 1.0  # type: ignore[misc]
    with pytest.raises(TypeError):
        plan.requests[("ambulance", "ALS")] = 5  # type: ignore[index]
    assert hash(plan) == hash(replace(plan))


@pytest.mark.parametrize(
    "changes, msg",
    [
        ({"requests": {("ambulance", "ALS"): 0}}, "count"),
        ({"requests": {("ambulance", "ALS"): 11}}, "count"),
        ({"radius_km": 10.0, "fallback_km": 10.0}, "fallback"),
        ({"hospital_unit": "burns", "route_needed": False}, "route"),
        ({"fired_rules": ("a", "a")}, "twice"),
        ({"radius_km": 0.0}, "radius"),
    ],
)
def test_plan_rep_invariant(changes: dict, msg: str) -> None:
    base = dict(
        fired_rules=("r",),
        requests={("ambulance", "ALS"): 1},
        radius_km=10.0,
        fallback_km=20.0,
        hospital_unit=None,
        route_needed=True,
        notify=(),
    )
    with pytest.raises(ValueError, match=msg):
        DispatchPlan(**{**base, **changes})


def test_result_is_frozen(engine: DispatchEngine) -> None:
    res = engine.handle({**CARDIAC, **BLUE})
    assert isinstance(res.assignments, tuple) and isinstance(res.notifications, tuple)
    assert isinstance(res.hospital, MappingProxyType)
    with pytest.raises(FrozenInstanceError):
        res.escalated = True  # type: ignore[misc]


def test_result_rep_invariant(engine: DispatchEngine) -> None:
    ok = engine.handle({**CARDIAC, **BLUE})
    a = ok.assignments[0]
    with pytest.raises(ValueError, match="twice"):
        replace(ok, assignments=(a, replace(a, distance_km=1.0)))
    with pytest.raises(ValueError, match="not requested"):
        replace(
            ok, assignments=(a, Assignment("FT-01", "fire_truck", None, "F-6", 1.0))
        )
    with pytest.raises(ValueError, match="more than requested"):
        replace(ok, assignments=(a, replace(a, resource_id="AMB-99")))
    with pytest.raises(ValueError, match="shortfall"):
        replace(ok, assignments=())
    with pytest.raises(ValueError, match="shortfall"):
        replace(ok, shortfalls=(Shortfall("ambulance", "ALS", 1, 1),))
    with pytest.raises(ValueError, match="supervisor"):
        replace(ok, hospital_shortfall="no hospital bed available")
    with pytest.raises(ValueError, match="route"):
        replace(ok, plan=replace(ok.plan, route_needed=False, hospital_unit=None))


def test_result_queue_must_match_shortfalls(engine: DispatchEngine) -> None:
    for _ in range(4):
        engine.handle({**CARDIAC, **BLUE})
    waiting = engine.handle({**CARDIAC, **BLUE})
    with pytest.raises(ValueError, match="queued"):
        replace(waiting, queued=())


# ---------------- concurrency ----------------


def test_concurrent_dispatch_and_release_keep_all_invariants(
    engine: DispatchEngine, db: str
) -> None:
    rng = random.Random(4)
    incidents = [
        rng.choice(
            [
                {**CARDIAC, **BLUE},
                {"type": "accident", "injured": 12, **BLUE},
                {"type": "crime", "armed": True, **SADDAR},
            ]
        )
        for _ in range(40)
    ]
    done: list[DispatchResult] = []
    errors: list[BaseException] = []
    lock = threading.Lock()
    barrier = threading.Barrier(8)

    def worker(chunk: list[dict]) -> None:
        try:
            barrier.wait()
            for inc in chunk:
                res = engine.handle(inc)
                with lock:
                    done.append(res)
                    victim = rng.choice(done) if rng.random() < 0.5 else None
                if victim is not None:
                    engine.release(victim.incident_id)
        except BaseException as e:  # pragma: no cover
            errors.append(e)

    threads = [
        threading.Thread(target=worker, args=(incidents[i::8],)) for i in range(8)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert (
        sql(
            db,
            "SELECT resource_id FROM assignments WHERE released=0 "
            "GROUP BY resource_id HAVING COUNT(*) > 1",
        )
        == []
    )
    active = sql(db, "SELECT COUNT(*) FROM assignments WHERE released=0")[0][0]
    assert sql(db, "SELECT COUNT(*) FROM resources WHERE status='assigned'") == [
        (active,)
    ]
    assert sql(
        db,
        "SELECT COUNT(*) FROM resources r JOIN assignments a ON a.resource_id = r.id "
        "AND a.released = 0 WHERE r.incident_id <> a.incident_id",
    ) == [(0,)]
    conn = connect(db)
    try:
        PendingQueue(conn).check_rep()
    finally:
        conn.close()


def test_summary_lists_shortfalls_and_queue(engine: DispatchEngine, db: str) -> None:
    conn = connect(db)
    conn.execute("UPDATE hospitals SET beds_available = 0")
    conn.close()
    for _ in range(4):
        engine.handle({**CARDIAC, **BLUE})
    text = engine.handle({**CARDIAC, **BLUE}).summary()
    assert 'SHORTFALL   : needed 1 ambulance WITH "ALS", assigned 0' in text
    assert "SHORTFALL   : no hospital bed available" in text
    assert 'queued      : 1 ambulance WITH "ALS"' in text
    assert "escalation  : search radius expanded to 20 km" in text
