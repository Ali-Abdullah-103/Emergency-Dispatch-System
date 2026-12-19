"""Race lab: run the safe or the unsafe executor under load and count conflicts.

`run(threads, incidents, fleet_size, executor, model, seed)` builds a fresh
temporary database with a fleet of `fleet_size` units, dispatches `incidents`
seeded random incidents with `threads` threads under the chosen concurrency
model, and returns a `RaceReport`. The temporary database is deleted
afterwards; the real database is never used.

Conflict detection (spec §6.8): every claim is logged. The executors publish
`unit_assigned` (claim) and `unit_released` (release) events on a bus that
belongs to this run, and the log is read back in publication order. A unit
claimed by a second incident without a release in between is a conflict. A
run only dispatches (no releases), so with the safe executor every unit is
claimed at most once. The report also counts double assignments directly in
the database (`db_double_assignments`) as a cross-check of the log.

The seed fixes the incidents (types and places), not the thread schedule:
two runs with the same seed may interleave differently.
"""

from __future__ import annotations

import os
import random
import shutil
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from agent.incident import Incident
from dsl.ast_nodes import Program
from dsl.db import HOSPITALS, RESOURCES, STATIONS, connect, init_db
from dsl.executor import DispatchResult, dispatch
from dsl.parser import parse
from runtime.dispatcher import run_message_passing, run_shared_memory
from runtime.events import EventBus
from runtime.unsafe_executor import prepare_unsafe_db, unsafe_dispatch

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"
EXECUTORS = ("safe", "unsafe")
MODELS = ("shared_memory", "message_passing")
MAX_THREADS = 64
MAX_INCIDENTS = 1000
MAX_FLEET = 200
DEFAULTS: dict[str, object] = {
    "threads": 8,
    "incidents": 40,
    "fleet_size": 12,
    "executor": "safe",
    "model": "shared_memory",
    "seed": 0,
}
DEFAULT_UNSAFE_SLEEP_S = 0.005
# area the random incidents fall in (Islamabad / Rawalpindi stations)
LAT_RANGE = (33.60, 33.73)
LON_RANGE = (72.98, 73.14)


@dataclass(frozen=True)
class Claim:
    """One entry of the claim log.

    AF: incident `incident_id` claimed (or released) unit `unit`.
    RI: action in {"claim", "release"}.
    """

    unit: str
    incident_id: str
    action: str

    def __post_init__(self) -> None:
        if self.action not in ("claim", "release"):
            raise ValueError(f"unknown claim action {self.action!r}")


def find_conflicts(log: Iterable[Claim]) -> list[tuple[str, str, str]]:
    """Find units claimed by a second incident without a release in between.

    Parameters
    ----------
    log : Iterable[Claim]
        Claims and releases in the order they happened.

    Returns
    -------
    list[tuple[str, str, str]]
        (unit, incident_a, incident_b) in log order: `incident_b` claimed the
        unit while `incident_a` still held it. `incident_b` then becomes the
        holder, so three claimants give two conflicts.

    Notes
    -----
    Pre: none. Post: a claim by the incident that already holds the unit, and
    a release by an incident that does not hold it, are not conflicts.
    """
    holder: dict[str, str] = {}
    conflicts: list[tuple[str, str, str]] = []
    for entry in log:
        current = holder.get(entry.unit)
        if entry.action == "claim":
            if current is not None and current != entry.incident_id:
                conflicts.append((entry.unit, current, entry.incident_id))
            holder[entry.unit] = entry.incident_id
        elif current == entry.incident_id:
            del holder[entry.unit]
    return conflicts


@dataclass(frozen=True)
class RaceReport:
    """Outcome of one race-lab run.

    AF: `incidents` incidents dispatched by `threads` threads with the
        `executor` executor under `model`, on a fleet of `fleet_size` units
        (incidents from `seed`): `conflicts` are the double claims found in
        the claim log, `double_assignments` how many there were,
        `db_double_assignments` the same count taken from the database,
        `shortfalls` the unit requests left under-filled, `elapsed_ms` the
        wall time of the dispatch phase, `errors` the dispatches that raised.
    RI: double_assignments == len(conflicts); all counts >= 0;
        elapsed_ms >= 0; executor in EXECUTORS; model in MODELS.
    """

    threads: int
    incidents: int
    fleet_size: int
    executor: str
    model: str
    seed: int
    double_assignments: int
    conflicts: tuple[tuple[str, str, str], ...]
    shortfalls: int
    elapsed_ms: float
    db_double_assignments: int
    errors: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.double_assignments != len(self.conflicts):
            raise ValueError("double_assignments must equal len(conflicts)")
        if (
            min(self.shortfalls, self.db_double_assignments, self.double_assignments)
            < 0
        ):
            raise ValueError("counts must be >= 0")
        if self.elapsed_ms < 0:
            raise ValueError("elapsed_ms must be >= 0")
        if self.executor not in EXECUTORS or self.model not in MODELS:
            raise ValueError("unknown executor or model")

    def summary(self) -> str:
        """Human-readable report (used by demo.py --race)."""
        lines = [
            f"Race lab: {self.executor} executor ({self.model}, {self.threads} "
            f"threads, {self.incidents} incidents, fleet {self.fleet_size}, "
            f"seed {self.seed})",
            f"  double assignments : {self.double_assignments}"
            f" (database: {self.db_double_assignments})",
        ]
        for unit, a, b in self.conflicts[:10]:
            lines.append(f"  conflict           : {unit} claimed by {a} and {b}")
        if len(self.conflicts) > 10:
            lines.append(f"  ...                  {len(self.conflicts) - 10} more")
        lines += [
            f"  shortfalls         : {self.shortfalls}",
            f"  elapsed            : {self.elapsed_ms:.0f} ms",
        ]
        if self.errors:
            lines.append(f"  errors             : {len(self.errors)}")
        return "\n".join(lines)


def build_fleet(size: int) -> list[tuple[str, str, str, str]]:
    """The lab fleet: seeded units interleaved by kind, then copies.

    Returns
    -------
    list[tuple[str, str, str, str]]
        (id, kind, capabilities, station). Units are taken round-robin across
        kinds (AMB-01, FT-01, POL-01, AMB-02, ...). Beyond the 31 seeded
        units, copies at the same stations follow (AMB-01-2, FT-01-2, ...).

    Raises
    ------
    ValueError
        If size is not in 1..MAX_FLEET.
    """
    if not 1 <= size <= MAX_FLEET:
        raise ValueError(f"fleet_size must be in 1..{MAX_FLEET}, got {size}")
    by_kind: dict[str, list[tuple[str, str, str, str]]] = {}
    for unit in RESOURCES:
        by_kind.setdefault(unit[1], []).append(unit)
    interleaved = []
    for i in range(max(len(v) for v in by_kind.values())):
        for units in by_kind.values():
            if i < len(units):
                interleaved.append(units[i])
    fleet = []
    for n in range(size):
        rid, kind, caps, station = interleaved[n % len(interleaved)]
        copy = n // len(interleaved) + 1
        fleet.append((rid if copy == 1 else f"{rid}-{copy}", kind, caps, station))
    return fleet


_TEMPLATES: tuple[Callable[[random.Random], dict[str, object]], ...] = (
    lambda r: {"type": "medical", "condition": "cardiac", "severity": "high"},
    lambda r: {"type": "accident", "injured": r.randint(1, 4)},
    lambda r: {"type": "fire", "building": "residential", "floors": r.randint(1, 5)},
    lambda r: {"type": "crime", "armed": r.random() < 0.5},
)


def make_incidents(n: int, seed: int) -> list[Incident]:
    """`n` random incidents (cardiac, accident, fire, crime) fixed by `seed`."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        facts = rng.choice(_TEMPLATES)(rng)
        out.append(
            Incident.from_mapping(
                {
                    **facts,
                    "description": f"race lab call {i + 1}",
                    "lat": round(rng.uniform(*LAT_RANGE), 4),
                    "lon": round(rng.uniform(*LON_RANGE), 4),
                    "location_name": "race lab",
                }
            )
        )
    return out


@lru_cache(maxsize=1)
def _program() -> Program:
    return parse(RULES.read_text(encoding="utf-8"))


def _create_lab_db(path: str, fleet_size: int, beds: int) -> None:
    init_db(path, seed=False)
    conn = connect(path)
    try:
        conn.execute("BEGIN")
        for rid, kind, caps, station in build_fleet(fleet_size):
            lat, lon = STATIONS[station]
            conn.execute(
                "INSERT INTO resources (id, kind, capabilities, station, lat, lon) "
                "VALUES (?,?,?,?,?,?)",
                (rid, kind, f",{caps},", station, lat, lon),
            )
        # beds are not what the lab races on: enough for every incident
        for hid, name, units, lat, lon, _ in HOSPITALS:
            conn.execute(
                "INSERT INTO hospitals VALUES (?,?,?,?,?,?)",
                (hid, name, f",{units},", lat, lon, beds),
            )
        conn.execute("COMMIT")
    finally:
        conn.close()


def _db_double_assignments(path: str) -> int:
    conn = connect(path)
    try:
        row = conn.execute(
            "SELECT COUNT(*) - COUNT(DISTINCT resource_id) FROM assignments "
            "WHERE released = 0"
        ).fetchone()
        return int(row[0])
    finally:
        conn.close()


def _check_int(name: str, value: int, high: int) -> None:
    if not 1 <= value <= high:
        raise ValueError(f"{name} must be in 1..{high}, got {value}")


def run(
    threads: int = 8,
    incidents: int = 40,
    fleet_size: int = 12,
    executor: str = "safe",
    model: str = "shared_memory",
    seed: int = 0,
    *,
    unsafe_sleep_s: float = DEFAULT_UNSAFE_SLEEP_S,
) -> RaceReport:
    """Run one race-lab experiment on a fresh temporary database.

    Parameters
    ----------
    threads : int
        Worker threads, 1..MAX_THREADS.
    incidents : int
        Incidents to dispatch, 1..MAX_INCIDENTS.
    fleet_size : int
        Units in the lab fleet, 1..MAX_FLEET (see build_fleet).
    executor : str
        "safe" (dsl.executor.dispatch) or "unsafe" (unsafe_dispatch).
    model : str
        "shared_memory" or "message_passing" (runtime.dispatcher).
    seed : int
        Fixes the incidents (make_incidents).
    unsafe_sleep_s : float
        Race window of the unsafe executor (ignored for "safe").

    Returns
    -------
    RaceReport

    Raises
    ------
    ValueError
        If a parameter is out of range or unknown.

    Notes
    -----
    Pre: none. Post: the temporary database is deleted; no other database
    was opened.
    """
    _check_int("threads", threads, MAX_THREADS)
    _check_int("incidents", incidents, MAX_INCIDENTS)
    _check_int("fleet_size", fleet_size, MAX_FLEET)
    if executor not in EXECUTORS:
        raise ValueError(f"executor must be one of {EXECUTORS}, got {executor!r}")
    if model not in MODELS:
        raise ValueError(f"model must be one of {MODELS}, got {model!r}")

    program = _program()
    work = make_incidents(incidents, seed)
    folder = tempfile.mkdtemp(prefix="edl-race-")
    try:
        db = os.path.join(folder, "race.db")
        _create_lab_db(db, fleet_size, beds=incidents)
        bus = EventBus()
        log = bus.subscribe()

        if executor == "unsafe":
            prepare_unsafe_db(db)

            def dispatch_fn(facts: dict[str, object]) -> DispatchResult:
                return unsafe_dispatch(
                    db, program, facts, bus=bus, sleep_s=unsafe_sleep_s
                )

        else:

            def dispatch_fn(facts: dict[str, object]) -> DispatchResult:
                return dispatch(db, program, facts, bus=bus)

        runner = run_shared_memory if model == "shared_memory" else run_message_passing
        start = time.perf_counter()
        outcomes = runner(dispatch_fn, work, threads)
        elapsed_ms = (time.perf_counter() - start) * 1000

        claims = [
            Claim(
                str(e.data["unit"]),
                str(e.data["incident_id"]),
                "claim" if e.kind == "unit_assigned" else "release",
            )
            for e in log.drain()
            if e.kind in ("unit_assigned", "unit_released")
        ]
        conflicts = find_conflicts(claims)
        db_doubles = _db_double_assignments(db)
    finally:
        shutil.rmtree(folder)

    return RaceReport(
        threads=threads,
        incidents=incidents,
        fleet_size=fleet_size,
        executor=executor,
        model=model,
        seed=seed,
        double_assignments=len(conflicts),
        conflicts=tuple(conflicts),
        shortfalls=sum(len(o.result.shortfalls) for o in outcomes if o.result),
        elapsed_ms=elapsed_ms,
        db_double_assignments=db_doubles,
        errors=tuple(
            f"{type(o.error).__name__}: {o.error}" for o in outcomes if o.error
        ),
    )
