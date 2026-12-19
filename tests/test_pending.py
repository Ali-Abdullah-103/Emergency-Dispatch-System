"""White-box tests for the pending FCFS queue (PROJECT_SPEC.md §6.7).

Partitions
----------
enqueue        : valid · count < 1 · radius <= 0
order          : oldest first; same timestamp -> lower id first
serve, request : oldest request can use the freed unit · oldest cannot (beyond its
                 radius / wrong capability) so a newer one gets it
serve, unit    : one freed unit · several freed units (nearest first, ties ->
                 lowest id) · freed unit no longer available (skipped) · no units
count          : partly served (count decreases) · fully served (row deleted)
cancel         : incident with requests · incident without
rep invariant  : holds after every operation · corrupted row detected
"""

import sqlite3
from collections.abc import Iterator

import pytest

from dsl.db import STATIONS, connect, init_db
from runtime.pending import PendingQueue, PendingRequest

BLUE = STATIONS["Blue Area"]
SADDAR = STATIONS["Saddar RWP"]
BAHRIA = STATIONS["Bahria Town"]


@pytest.fixture
def conn(tmp_path) -> Iterator[sqlite3.Connection]:
    path = str(tmp_path / "pending.db")
    init_db(path)
    c = connect(path)
    c.execute("UPDATE resources SET status='assigned', incident_id='BUSY'")
    c.execute(
        "INSERT INTO incidents (id, payload) VALUES ('BUSY','{}'), ('OLD','{}'), ('NEW','{}')"
    )
    yield c
    c.close()


def free(conn: sqlite3.Connection, *ids: str) -> list[str]:
    """Make units available, as release_incident does, and return their ids."""
    for i in ids:
        conn.execute(
            "UPDATE resources SET status='available', incident_id=NULL WHERE id=?", (i,)
        )
    return list(ids)


def add(
    q: PendingQueue,
    incident: str,
    where: tuple[float, float],
    kind: str = "ambulance",
    cap: str | None = "ALS",
    count: int = 1,
    radius: float = 40.0,
) -> PendingRequest:
    return q.enqueue(incident, kind, cap, count, where[0], where[1], radius)


# ---------------- enqueue / order / cancel ----------------


def test_enqueue_and_fcfs_order(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    first = add(q, "OLD", BLUE, count=2)
    second = add(q, "NEW", SADDAR)
    assert [r.id for r in q.requests()] == [first.id, second.id]
    assert first.count_remaining == 2 and first.max_radius_km == 40.0
    assert first.created_at <= second.created_at


@pytest.mark.parametrize("count, radius", [(0, 10.0), (-1, 10.0), (1, 0.0), (1, -5.0)])
def test_enqueue_precondition(
    conn: sqlite3.Connection, count: int, radius: float
) -> None:
    with pytest.raises(ValueError):
        PendingQueue(conn).enqueue("OLD", "ambulance", "ALS", count, *BLUE, radius)


def test_cancel_incident_removes_only_its_requests(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", BLUE)
    add(q, "OLD", BLUE, kind="fire_truck", cap="ladder")
    keep = add(q, "NEW", BLUE)
    cancelled = q.cancel_incident("OLD")
    assert len(cancelled) == 2 and {r.incident_id for r in cancelled} == {"OLD"}
    assert [r.id for r in q.requests()] == [keep.id]
    assert q.cancel_incident("NOBODY") == []


# ---------------- serve: the FCFS key test ----------------


def test_oldest_request_gets_the_freed_unit_even_if_a_newer_one_is_closer(
    conn: sqlite3.Connection,
) -> None:
    q = PendingQueue(conn)
    old = add(q, "OLD", BAHRIA)  # ~21 km from Blue Area
    add(q, "NEW", BLUE)  # 0 km from Blue Area
    served = q.serve(free(conn, "AMB-03"))  # ALS ambulance stationed at Blue Area
    assert [(s.request_id, s.incident_id, s.resource_id) for s in served] == [
        (old.id, "OLD", "AMB-03")
    ]
    assert served[0].distance_km > 20
    assert [r.incident_id for r in q.requests()] == ["NEW"]
    row = conn.execute(
        "SELECT status, incident_id FROM resources WHERE id='AMB-03'"
    ).fetchone()
    assert tuple(row) == ("assigned", "OLD")
    active = conn.execute(
        "SELECT incident_id FROM assignments WHERE resource_id='AMB-03' AND released=0"
    ).fetchall()
    assert [r[0] for r in active] == ["OLD"]


def test_request_beyond_its_radius_is_skipped(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", BAHRIA, radius=5.0)  # AMB-03 is ~21 km away: too far for OLD
    add(q, "NEW", BLUE)
    served = q.serve(free(conn, "AMB-03"))
    assert [s.incident_id for s in served] == ["NEW"]
    assert [r.incident_id for r in q.requests()] == ["OLD"]


def test_capability_must_match(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", BLUE, cap="ALS")
    add(q, "NEW", BLUE, cap="BLS")
    served = q.serve(free(conn, "AMB-04"))  # BLS
    assert [s.incident_id for s in served] == ["NEW"]


def test_request_without_capability_takes_nearest_then_lowest_id(
    conn: sqlite3.Connection,
) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", SADDAR, cap=None, count=1)
    # AMB-10 (BLS) and AMB-09 (ALS) are both at Saddar: equal distance -> AMB-09
    served = q.serve(free(conn, "AMB-10", "AMB-09", "AMB-03"))
    assert [s.resource_id for s in served] == ["AMB-09"]


def test_partial_then_full_service(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    req = add(q, "OLD", BLUE, count=3)
    served = q.serve(free(conn, "AMB-01", "AMB-03"))
    assert [s.resource_id for s in served] == ["AMB-03", "AMB-01"]  # nearest first
    assert [s.remaining for s in served] == [2, 1]
    assert [(r.id, r.count_remaining) for r in q.requests()] == [(req.id, 1)]
    served = q.serve(free(conn, "AMB-06"))
    assert served[0].remaining == 0
    assert q.requests() == []  # count reached 0 -> row deleted


def test_freed_unit_that_was_taken_meanwhile_is_skipped(
    conn: sqlite3.Connection,
) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", BLUE)
    ids = free(conn, "AMB-03")
    conn.execute(
        "UPDATE resources SET status='assigned', incident_id='BUSY' WHERE id='AMB-03'"
    )
    assert q.serve(ids) == []
    assert len(q.requests()) == 1


def test_serve_with_nothing_freed(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", BLUE)
    assert q.serve([]) == []


# ---------------- rep invariant ----------------


def test_check_rep_detects_a_corrupted_row(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", BLUE)
    q.check_rep()
    conn.execute("UPDATE pending_requests SET count_remaining = 0")
    with pytest.raises(AssertionError, match="count_remaining"):
        q.check_rep()


def test_check_rep_detects_a_bad_radius(conn: sqlite3.Connection) -> None:
    q = PendingQueue(conn)
    add(q, "OLD", BLUE)
    conn.execute("UPDATE pending_requests SET max_radius_km = 0")
    with pytest.raises(AssertionError, match="max_radius_km"):
        q.check_rep()
