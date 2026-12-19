"""Tests for the two concurrency models in runtime/dispatcher.py (spec §6.8).

Partitions
----------
model          : message passing (Dispatcher, run_message_passing) ·
                 shared memory (run_shared_memory)
workers        : 1 · many · fewer incidents than workers · 0 (rejected)
incidents      : none · some · many
dispatch fn    : succeeds · raises (outcome carries the error, worker survives)
lifecycle      : context manager · explicit shutdown · submit after shutdown ·
                 shutdown twice · submit before start
real engine    : both models on a real DB -> every incident dispatched once,
                 no unit double-assigned
"""

import threading
import time
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pytest

from agent.incident import Incident
from dsl.db import connect, init_db
from dsl.engine import DispatchEngine
from runtime.dispatcher import (
    DispatchOutcome,
    Dispatcher,
    run_message_passing,
    run_shared_memory,
)

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"


def incident(i: int, type_: str = "medical") -> Incident:
    return Incident.from_mapping(
        {
            "type": type_,
            "condition": "cardiac",
            "description": f"call {i}",
            "lat": 33.70,
            "lon": 73.05,
            "location_name": "Blue Area",
        }
    )


class FakeEngine:
    """Records calls; raises for incidents whose description ends in 'boom'."""

    def __init__(self, delay: float = 0.0) -> None:
        self.delay = delay
        self.calls: list[str] = []
        self.threads: set[str] = set()
        self._lock = threading.Lock()

    def __call__(self, facts: Mapping[str, object]) -> object:
        time.sleep(self.delay)
        with self._lock:
            self.calls.append(str(facts["description"]))
            self.threads.add(threading.current_thread().name)
        if str(facts["description"]).endswith("boom"):
            raise RuntimeError("engine failed")
        return f"result for {facts['description']}"


RUNNERS = [run_message_passing, run_shared_memory]


# ---------------- both models, fake engine ----------------


@pytest.mark.parametrize("runner", RUNNERS)
@pytest.mark.parametrize("workers, n", [(1, 5), (4, 20), (8, 3), (3, 0)])
def test_every_incident_dispatched_exactly_once(runner, workers: int, n: int) -> None:
    fake = FakeEngine()
    outcomes = runner(fake, [incident(i) for i in range(n)], workers)
    assert sorted(fake.calls) == sorted(f"call {i}" for i in range(n))
    assert [o.ticket for o in outcomes] == list(range(n))  # sorted by ticket
    assert all(
        o.error is None and o.result == f"result for call {o.ticket}" for o in outcomes
    )
    assert all(o.incident.description == f"call {o.ticket}" for o in outcomes)


@pytest.mark.parametrize("runner", RUNNERS)
def test_work_is_spread_over_workers(runner) -> None:
    fake = FakeEngine(delay=0.01)
    runner(fake, [incident(i) for i in range(16)], 4)
    assert len(fake.threads) > 1


@pytest.mark.parametrize("runner", RUNNERS)
def test_errors_are_reported_and_workers_survive(runner) -> None:
    incs = [incident(0), replace(incident(1), description="boom"), incident(2)]
    outcomes = runner(FakeEngine(), incs, 2)
    assert [o.error is None for o in outcomes] == [True, False, True]
    bad = outcomes[1]
    assert isinstance(bad.error, RuntimeError) and bad.result is None


@pytest.mark.parametrize("runner", RUNNERS)
def test_zero_workers_rejected(runner) -> None:
    with pytest.raises(ValueError):
        runner(FakeEngine(), [incident(0)], 0)


def test_outcome_rep_invariant() -> None:
    with pytest.raises(ValueError):
        DispatchOutcome(0, incident(0), None, None, "w")
    with pytest.raises(ValueError):
        DispatchOutcome(0, incident(0), "r", RuntimeError(), "w")


# ---------------- Dispatcher lifecycle ----------------


def test_dispatcher_context_manager_and_result_queue() -> None:
    fake = FakeEngine()
    with Dispatcher(fake, workers=3) as d:
        tickets = [d.submit(incident(i)) for i in range(6)]
    assert tickets == list(range(6))
    got = sorted(d.drain_results(), key=lambda o: o.ticket)
    assert [o.ticket for o in got] == tickets
    assert d.drain_results() == []


def test_sentinel_shutdown_stops_every_worker() -> None:
    d = Dispatcher(FakeEngine(), workers=4)
    d.start()
    d.shutdown()
    assert not d.alive_workers()
    d.shutdown()  # second shutdown is a no-op
    with pytest.raises(RuntimeError, match="shut down"):
        d.submit(incident(0))


def test_submit_before_start_is_rejected() -> None:
    with pytest.raises(RuntimeError, match="not started"):
        Dispatcher(FakeEngine(), workers=1).submit(incident(0))


def test_shutdown_waits_for_queued_work() -> None:
    fake = FakeEngine(delay=0.01)
    d = Dispatcher(fake, workers=2)
    d.start()
    for i in range(10):
        d.submit(incident(i))
    d.shutdown()  # sentinels go behind the queued incidents
    assert len(fake.calls) == 10 and len(d.drain_results()) == 10


# ---------------- real engine ----------------


@pytest.mark.parametrize("runner", RUNNERS)
def test_real_engine_never_double_assigns(runner, tmp_path: Path) -> None:
    db = str(tmp_path / "disp.db")
    init_db(db)
    engine = DispatchEngine.from_file(RULES, db)
    outcomes = runner(engine.handle, [incident(i) for i in range(30)], 6)
    assert all(o.error is None for o in outcomes)
    ids = [a.resource_id for o in outcomes for a in o.result.assignments]
    # all 5 ALS ambulances lie within cardiac_arrest's 20 km fallback of
    # (33.70, 73.05) (AMB-12 at ~19.8 km): each is assigned exactly once
    assert len(ids) == len(set(ids)) == 5
    conn = connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0] == 30
    finally:
        conn.close()
