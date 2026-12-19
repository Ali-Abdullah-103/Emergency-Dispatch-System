"""Tests for the race lab (runtime/race_lab.py, spec §6.8).

Partitions
----------
find_conflicts : no claims · one claim · same unit, two incidents (conflict) ·
                 claim, release, claim (no conflict) · three claimants (two
                 conflicts) · same incident claims twice (no conflict) ·
                 release of a unit nobody holds
fleet          : size 1 · 31 (whole seeded fleet) · > 31 (copies) · kinds
                 interleaved · out of range
incidents      : same seed -> same list · different seed -> different list ·
                 all valid Incidents
parameters     : each out of range / unknown executor or model -> ValueError
report         : RI (double_assignments == len(conflicts), counts >= 0)
acceptance     : unsafe -> >= 1 conflict within 20 runs at default settings
                 (both models); safe -> 0 conflicts (quick here, 1000 runs slow);
                 the claim log agrees with the database
cleanup        : the temporary database is removed after every run
"""

import os
import tempfile
from typing import Any

import pytest

from agent.incident import Incident
from runtime.race_lab import (
    DEFAULTS,
    MODELS,
    Claim,
    RaceReport,
    build_fleet,
    find_conflicts,
    make_incidents,
    run,
)


def c(unit: str, incident: str) -> Claim:
    return Claim(unit, incident, "claim")


def r(unit: str, incident: str) -> Claim:
    return Claim(unit, incident, "release")


# ---------------- find_conflicts ----------------


@pytest.mark.parametrize(
    "log, expected",
    [
        ([], []),
        ([c("A1", "I1")], []),
        ([c("A1", "I1"), c("A1", "I2")], [("A1", "I1", "I2")]),
        ([c("A1", "I1"), r("A1", "I1"), c("A1", "I2")], []),
        (
            [c("A1", "I1"), c("A1", "I2"), c("A1", "I3")],
            [("A1", "I1", "I2"), ("A1", "I2", "I3")],
        ),
        ([c("A1", "I1"), c("A1", "I1")], []),
        ([r("A1", "I1"), c("A1", "I2")], []),
        (
            [c("A1", "I1"), c("B1", "I2"), c("B1", "I1"), r("A1", "I1"), c("A1", "I3")],
            [("B1", "I2", "I1")],
        ),
    ],
)
def test_find_conflicts(log: list[Claim], expected: list[tuple[str, str, str]]) -> None:
    assert find_conflicts(log) == expected


def test_claim_rejects_unknown_action() -> None:
    with pytest.raises(ValueError):
        Claim("A1", "I1", "steal")


# ---------------- fleet and incidents ----------------


def test_fleet_interleaves_kinds_and_keeps_real_ids() -> None:
    fleet = build_fleet(6)
    assert [u[0] for u in fleet] == [
        "AMB-01",
        "FT-01",
        "POL-01",
        "AMB-02",
        "FT-02",
        "POL-02",
    ]
    assert len(build_fleet(1)) == 1


def test_fleet_beyond_the_seeded_units_adds_copies() -> None:
    whole = build_fleet(31)
    assert len({u[0] for u in whole}) == 31
    bigger = build_fleet(40)
    ids = [u[0] for u in bigger]
    assert len(set(ids)) == 40 and ids[:31] == [u[0] for u in whole]
    assert ids[31] == "AMB-01-2"
    assert bigger[31][1:] == whole[0][1:]  # same kind, capabilities, station


@pytest.mark.parametrize("size", [0, 201])
def test_fleet_size_out_of_range(size: int) -> None:
    with pytest.raises(ValueError):
        build_fleet(size)


def test_incidents_are_seeded_and_valid() -> None:
    a, b = make_incidents(30, seed=7), make_incidents(30, seed=7)
    assert a == b and all(isinstance(i, Incident) for i in a)
    assert make_incidents(30, seed=8) != a
    assert len({i.type for i in a}) > 1


# ---------------- parameters and report ----------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"threads": 0},
        {"threads": 65},
        {"incidents": 0},
        {"incidents": 1001},
        {"fleet_size": 0},
        {"executor": "fast"},
        {"model": "actors"},
    ],
)
def test_bad_parameters(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        run(**kwargs)


def test_report_rep_invariant() -> None:
    base: dict[str, Any] = dict(
        threads=1,
        incidents=1,
        fleet_size=1,
        executor="safe",
        model="shared_memory",
        seed=0,
        shortfalls=0,
        elapsed_ms=1.0,
        db_double_assignments=0,
        errors=(),
    )
    with pytest.raises(ValueError):
        RaceReport(double_assignments=1, conflicts=(), **base)
    with pytest.raises(ValueError):
        RaceReport(double_assignments=0, conflicts=(), **{**base, "shortfalls": -1})
    ok = RaceReport(double_assignments=1, conflicts=(("A", "I1", "I2"),), **base)
    assert ok.conflicts == (("A", "I1", "I2"),)


# ---------------- acceptance ----------------


@pytest.mark.parametrize("model", MODELS)
def test_unsafe_finds_a_conflict_within_20_runs(model: str) -> None:
    for seed in range(20):
        report = run(executor="unsafe", model=model, seed=seed)
        assert report.errors == ()
        # the claim log and the database tell the same story
        assert report.double_assignments == report.db_double_assignments
        if report.conflicts:
            break
    assert report.double_assignments >= 1
    unit, a, b = report.conflicts[0]
    assert a != b and unit


@pytest.mark.parametrize("model", MODELS)
def test_safe_has_no_conflicts_quick(model: str) -> None:
    for seed in range(5):
        report = run(executor="safe", model=model, seed=seed)
        assert report.errors == ()
        assert report.conflicts == () and report.double_assignments == 0
        assert report.db_double_assignments == 0
        assert report.shortfalls > 0  # default fleet is small: contention happened


def test_defaults_describe_a_contended_run() -> None:
    report = run()
    assert (
        report.threads,
        report.incidents,
        report.fleet_size,
        report.executor,
        report.model,
        report.seed,
    ) == (
        DEFAULTS["threads"],
        DEFAULTS["incidents"],
        DEFAULTS["fleet_size"],
        DEFAULTS["executor"],
        DEFAULTS["model"],
        DEFAULTS["seed"],
    )
    assert report.elapsed_ms > 0


def test_temporary_database_is_removed() -> None:
    before = set(os.listdir(tempfile.gettempdir()))
    run(executor="unsafe", incidents=5)
    run(executor="safe", incidents=5)
    leftover = {
        n
        for n in set(os.listdir(tempfile.gettempdir())) - before
        if n.startswith("edl-race-")
    }
    assert leftover == set()


@pytest.mark.slow
def test_safe_has_zero_conflicts_over_1000_runs() -> None:
    total = 0
    for seed in range(1000):
        report = run(executor="safe", model=MODELS[seed % 2], seed=seed)
        assert report.errors == ()
        total += report.double_assignments + report.db_double_assignments
    assert total == 0
