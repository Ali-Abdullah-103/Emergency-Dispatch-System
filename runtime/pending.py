"""Pending FCFS queue of unmet unit requests (spec §6.7).

When the executor cannot fill a request, the unmet part is stored in the
`pending_requests` table. When an incident is released, the freed units serve
the queue first come, first served: requests are visited oldest first
(``ORDER BY created_at, id``) and each one takes the nearest matching freed
units that lie within its own `max_radius_km`. A newer request never jumps the
queue, even if it is closer to the freed unit (the ELASPY reference model).

The queue works on a connection whose write transaction the caller owns: it
never begins, commits or rolls back, so queue changes commit or roll back
together with the dispatch or release that caused them.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

_COLUMNS = (
    "id, incident_id, kind, capability, count_remaining, lat, lon, "
    "max_radius_km, created_at"
)
_FCFS = "ORDER BY created_at, id"


@dataclass(frozen=True)
class PendingRequest:
    """One unmet unit request waiting for units to be freed.

    AF: incident `incident_id` still needs `count_remaining` units of `kind`
        (with `capability`, or any capability if None), coming from no farther
        than `max_radius_km` from (lat, lon); queued at `created_at`.
    RI: count_remaining >= 1; max_radius_km > 0.
    """

    id: int
    incident_id: str
    kind: str
    capability: str | None
    count_remaining: int
    lat: float
    lon: float
    max_radius_km: float
    created_at: str


@dataclass(frozen=True)
class ServedRequest:
    """One freed unit handed to a pending request.

    AF: unit `resource_id` was assigned to `incident_id` for request
        `request_id`, `distance_km` away; `remaining` units are still needed
        (0 means the request is complete and was removed).
    RI: remaining >= 0; distance_km >= 0.
    """

    request_id: int
    incident_id: str
    resource_id: str
    kind: str
    capability: str | None
    distance_km: float
    remaining: int


def _row_to_request(row: sqlite3.Row) -> PendingRequest:
    return PendingRequest(
        id=row["id"],
        incident_id=row["incident_id"],
        kind=row["kind"],
        capability=row["capability"],
        count_remaining=row["count_remaining"],
        lat=row["lat"],
        lon=row["lon"],
        max_radius_km=row["max_radius_km"],
        created_at=row["created_at"],
    )


class PendingQueue:
    """FCFS queue of unmet unit requests stored in `pending_requests`.

    AF: the rows of pending_requests ordered by (created_at, id) are the queue,
        oldest request first.
    RI: every row has count_remaining >= 1 (a request that reaches 0 is
        deleted) and max_radius_km > 0. Checked by `check_rep` after every
        mutation.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        """
        Parameters
        ----------
        conn : sqlite3.Connection
            Connection from `dsl.db.connect` (rows as sqlite3.Row, the
            distance_km function registered). Mutating methods must be called
            inside the caller's write transaction.
        """
        self._conn = conn

    # ------------------------------------------------------------ reading

    def requests(self) -> list[PendingRequest]:
        """All waiting requests, oldest first."""
        rows = self._conn.execute(
            f"SELECT {_COLUMNS} FROM pending_requests {_FCFS}"
        ).fetchall()
        return [_row_to_request(r) for r in rows]

    def check_rep(self) -> None:
        """Assert the representation invariant.

        Raises
        ------
        AssertionError
            If a row has count_remaining < 1 or max_radius_km <= 0.
        """
        bad = self._conn.execute(
            "SELECT id FROM pending_requests WHERE count_remaining < 1"
        ).fetchall()
        assert not bad, f"pending request(s) {[r[0] for r in bad]}: count_remaining < 1"
        bad = self._conn.execute(
            "SELECT id FROM pending_requests WHERE NOT max_radius_km > 0"
        ).fetchall()
        assert not bad, f"pending request(s) {[r[0] for r in bad]}: max_radius_km <= 0"

    # ------------------------------------------------------------ mutating

    def enqueue(
        self,
        incident_id: str,
        kind: str,
        capability: str | None,
        count: int,
        lat: float,
        lon: float,
        max_radius_km: float,
    ) -> PendingRequest:
        """Append an unmet request to the end of the queue.

        Returns
        -------
        PendingRequest
            The stored request.

        Raises
        ------
        ValueError
            If count < 1 or max_radius_km <= 0.

        Notes
        -----
        Pre: inside the caller's write transaction.
        Post: the request is the newest in the queue; RI holds.
        """
        if count < 1:
            raise ValueError(f"count must be >= 1, got {count}")
        if not max_radius_km > 0:
            raise ValueError(f"max_radius_km must be > 0, got {max_radius_km}")
        cur = self._conn.execute(
            "INSERT INTO pending_requests "
            "(incident_id, kind, capability, count_remaining, lat, lon, max_radius_km) "
            "VALUES (?,?,?,?,?,?,?)",
            (incident_id, kind, capability, count, lat, lon, max_radius_km),
        )
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM pending_requests WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        self.check_rep()
        return _row_to_request(row)

    def cancel_incident(self, incident_id: str) -> list[PendingRequest]:
        """Remove every waiting request of one incident.

        Returns
        -------
        list[PendingRequest]
            The removed requests, oldest first (empty if there were none).

        Notes
        -----
        Pre: inside the caller's write transaction.
        Post: no request of `incident_id` is queued; the order of the others
        is unchanged; RI holds.
        """
        removed = [r for r in self.requests() if r.incident_id == incident_id]
        self._conn.execute(
            "DELETE FROM pending_requests WHERE incident_id = ?", (incident_id,)
        )
        self.check_rep()
        return removed

    def serve(self, freed_ids: Iterable[str]) -> list[ServedRequest]:
        """Hand freed units to waiting requests, first come, first served.

        Parameters
        ----------
        freed_ids : Iterable[str]
            Units that have just been made available.

        Returns
        -------
        list[ServedRequest]
            One entry per unit handed out, in the order they were assigned.

        Notes
        -----
        Pre: inside the caller's write transaction.
        Post: requests were visited oldest first; each took the nearest
        (ties: lowest id) still-available freed units of its kind and
        capability within its max_radius_km, up to count_remaining. Every
        unit handed out is marked assigned with an active assignment row.
        Requests that reached 0 are deleted; RI holds. Freed units nobody
        needs stay available.
        """
        pool = sorted(set(freed_ids))
        served: list[ServedRequest] = []
        if not pool:
            return served
        for req in self.requests():
            if not pool:
                break
            params: list[object] = [req.lat, req.lon, req.kind]
            cap_clause = ""
            if req.capability is not None:
                cap_clause = "AND capabilities LIKE ?"
                params.append(f"%,{req.capability},%")
            marks = ",".join("?" * len(pool))
            params += [*pool, req.max_radius_km]
            candidates = self._conn.execute(
                f"""
                SELECT id, distance_km(?, ?, lat, lon) AS d FROM resources
                WHERE status = 'available' AND kind = ? {cap_clause}
                  AND id IN ({marks}) AND d <= ?
                ORDER BY d, id
                """,
                params,
            ).fetchall()
            remaining = req.count_remaining
            for unit in candidates:
                if remaining == 0:
                    break
                cur = self._conn.execute(
                    "UPDATE resources SET status='assigned', incident_id=? "
                    "WHERE id=? AND status='available'",
                    (req.incident_id, unit["id"]),
                )
                if cur.rowcount != 1:
                    continue
                self._conn.execute(
                    "INSERT INTO assignments (incident_id, resource_id, distance_km) "
                    "VALUES (?,?,?)",
                    (req.incident_id, unit["id"], unit["d"]),
                )
                pool.remove(unit["id"])
                remaining -= 1
                served.append(
                    ServedRequest(
                        req.id,
                        req.incident_id,
                        unit["id"],
                        req.kind,
                        req.capability,
                        unit["d"],
                        remaining,
                    )
                )
            if remaining == 0:
                self._conn.execute(
                    "DELETE FROM pending_requests WHERE id = ?", (req.id,)
                )
            elif remaining != req.count_remaining:
                self._conn.execute(
                    "UPDATE pending_requests SET count_remaining = ? WHERE id = ?",
                    (remaining, req.id),
                )
        self.check_rep()
        return served
