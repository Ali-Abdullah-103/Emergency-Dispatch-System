"""Tests for the thread-safe event bus (PROJECT_SPEC.md §6.9).

Partitions
----------
subscribers : 0 · 1 · many · unsubscribed (closed) subscription
kind        : each spec kind · unknown kind
publishers  : one thread · many threads at once (no loss, same order everywhere)
reading     : get with an event waiting · get timing out on an empty queue · drain
event value : data is read-only · seq strictly increasing
"""

import queue
import threading

import pytest

from runtime.events import EVENT_KINDS, Event, EventBus, default_bus


def test_spec_event_kinds_are_known() -> None:
    for kind in (
        "unit_assigned",
        "unit_released",
        "pending_enqueued",
        "pending_served",
        "bed_reserved",
        "bed_released",
        "rule_approved",
    ):
        assert kind in EVENT_KINDS


def test_publish_without_subscribers_is_fine() -> None:
    ev = EventBus().publish("unit_released", unit="AMB-01")
    assert ev.kind == "unit_released" and ev.data["unit"] == "AMB-01"


def test_every_subscriber_gets_every_event_in_order() -> None:
    bus = EventBus()
    a, b = bus.subscribe(), bus.subscribe()
    bus.publish("unit_assigned", unit="AMB-03", incident_id="INC-0001")
    bus.publish("bed_reserved", hospital_id="H-PIMS", incident_id="INC-0001")
    for sub in (a, b):
        kinds = [e.kind for e in sub.drain()]
        assert kinds == ["unit_assigned", "bed_reserved"]
        assert sub.drain() == []


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown event kind"):
        EventBus().publish("unit_teleported")


def test_closed_subscription_receives_nothing() -> None:
    bus = EventBus()
    with bus.subscribe() as sub:
        bus.publish("unit_released", unit="AMB-01")
    bus.publish("unit_released", unit="AMB-02")
    assert [e.data["unit"] for e in sub.drain()] == ["AMB-01"]
    assert bus.subscriber_count() == 0


def test_get_waits_and_times_out() -> None:
    bus = EventBus()
    sub = bus.subscribe()
    with pytest.raises(queue.Empty):
        sub.get(timeout=0.01)
    bus.publish("pending_served", request_id=1)
    assert sub.get(timeout=1).kind == "pending_served"


def test_event_is_immutable_and_sequenced() -> None:
    bus = EventBus()
    e1 = bus.publish("unit_released", unit="AMB-01")
    e2 = bus.publish("unit_released", unit="AMB-02")
    assert isinstance(e1, Event) and e2.seq > e1.seq
    with pytest.raises(TypeError):
        e1.data["unit"] = "X"  # type: ignore[index]


def test_concurrent_publishers_lose_nothing_and_agree_on_order() -> None:
    bus = EventBus()
    subs = [bus.subscribe() for _ in range(3)]
    n_threads, per_thread = 8, 250
    barrier = threading.Barrier(n_threads)

    def publisher(t: int) -> None:
        barrier.wait()
        for i in range(per_thread):
            bus.publish("unit_assigned", thread=t, i=i)

    threads = [threading.Thread(target=publisher, args=(t,)) for t in range(n_threads)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    orders = [[e.seq for e in s.drain()] for s in subs]
    assert len(orders[0]) == n_threads * per_thread
    assert orders[0] == sorted(orders[0])  # seq increases in delivery order
    assert orders[0] == orders[1] == orders[2]  # every subscriber sees one order


def test_default_bus_is_a_singleton() -> None:
    assert default_bus() is default_bus()
