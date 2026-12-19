"""Tests for the agent loop (PROJECT_SPEC.md §4: perceive → verify input → decide →
act → verify outcome).

Partitions
----------
extraction : complete · location missing · type missing · both missing
overrides  : none · fill a missing field by place name ("location") · fill by raw
             fields · override an extracted field · invalid value (RI violation) ·
             unknown place name
outcome    : no shortfall · shortfall (supervisor notified) · postcondition
             violated (white-box, forged result)
report     : §1.1 sentence → exact §1.1 text · no rules fired · shortfall lines
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from agent.agent import AgentOutcome, DispatchAgent, OutcomeError, format_report
from agent.extractor import RuleBasedExtractor
from dsl.db import init_db
from dsl.engine import DispatchEngine
from dsl.executor import Assignment, DispatchResult

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"

SPEC_SENTENCE = "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped"
SPEC_REPORT = """\
Incident   : type=fire floors=14 injured=2 trapped=true location=Blue Area (33.7100, 73.0550)
Rules fired: burn_victims, trapped_persons, fire_highrise
Assigned   : AMB-03 ambulance [ALS] Blue Area 0.0 km
             FT-01 fire_truck [rescue] F-6 2.8 km
             FT-02 fire_truck [ladder] Blue Area 0.0 km
             FT-09 fire_truck [ladder] Chak Shahzad 9.6 km
             POL-02 police_unit [traffic] Blue Area 0.0 km
Hospital   : PIMS Islamabad (burns), 1.0 km
Notify     : fire_chief"""


@pytest.fixture
def agent(tmp_path: Path) -> DispatchAgent:
    db = str(tmp_path / "agent.db")
    init_db(db)
    return DispatchAgent(DispatchEngine.from_file(RULES, db))


def test_spec_example_end_to_end(agent: DispatchAgent) -> None:
    out = agent.handle(SPEC_SENTENCE)
    assert out.dispatched and out.missing == ()
    assert out.incident is not None
    assert out.incident.description == SPEC_SENTENCE
    assert format_report(out) == SPEC_REPORT


def test_default_extractor_is_rule_based(agent: DispatchAgent) -> None:
    assert isinstance(agent.extractor, RuleBasedExtractor)
    assert agent.perceive("Fire in G-9").source == "rules"


def test_free_text_reaches_matches_rule(agent: DispatchAgent) -> None:
    out = agent.handle("Strong smell of gas leaking near G-9 market")
    assert out.result is not None
    assert out.result.plan.fired_rules == ("hazmat_spill",)


# ---------------- verify input: missing-field follow-up ----------------


def test_missing_location_stops_before_dispatch(agent: DispatchAgent) -> None:
    out = agent.handle("Car crash, three people injured")
    assert not out.dispatched
    assert out.missing == ("location",)
    assert out.incident is None and out.result is None
    assert format_report(out).splitlines() == [
        "Extracted  : type=accident injured=3",
        "Missing    : location",
    ]


def test_operator_fills_missing_location_by_place_name(agent: DispatchAgent) -> None:
    out = agent.handle("Car crash, three people injured", {"location": "G-9"})
    assert out.dispatched and out.incident is not None
    assert out.incident.location_name == "G-9"
    assert out.result is not None
    assert out.result.plan.fired_rules == ("accident_major",)


def test_operator_fills_missing_fields_by_raw_values(agent: DispatchAgent) -> None:
    out = agent.handle(
        "Please hurry!",
        {"type": "medical", "lat": 33.7, "lon": 73.05, "location_name": "Caller GPS"},
    )
    assert out.dispatched and out.incident is not None
    assert out.incident.type == "medical"


def test_both_missing_listed(agent: DispatchAgent) -> None:
    assert agent.handle("Please hurry!").missing == ("type", "location")


def test_override_replaces_an_extracted_value(agent: DispatchAgent) -> None:
    out = agent.handle("Car crash in G-9, one person hurt", {"injured": 12})
    assert out.result is not None
    assert out.result.plan.fired_rules == ("mass_casualty", "accident_major")


def test_override_violating_rep_invariant_raises(agent: DispatchAgent) -> None:
    with pytest.raises(ValueError, match="floors"):
        agent.handle("Fire in G-9", {"floors": 0})


def test_unknown_place_name_raises(agent: DispatchAgent) -> None:
    with pytest.raises(ValueError, match="unknown place"):
        agent.handle("Fire!", {"location": "Atlantis"})


# ---------------- verify outcome ----------------


def test_shortfall_is_reported_and_supervisor_notified(agent: DispatchAgent) -> None:
    for _ in range(2):
        agent.handle("Bus overturned in Blue Area, 12 people injured")
    out = agent.handle("Bus overturned in Blue Area, 12 people injured")
    assert out.result is not None and out.result.shortfalls
    report = format_report(out)
    assert "Shortfall  : needed" in report
    assert "supervisor" in report.splitlines()[-1]


@pytest.mark.parametrize(
    "make, msg",
    [
        (lambda r: replace(r, assignments=(r.assignments[0],) * 2), "twice"),
        (lambda r: replace(r, assignments=()), "shortfall"),
        (
            lambda r: replace(
                r,
                assignments=(
                    *r.assignments,
                    Assignment("AMB-99", "ambulance", "ALS", "X", 1.0),
                ),
            ),
            "more than requested",
        ),
    ],
)
def test_forged_results_are_rejected_when_built(
    agent: DispatchAgent, make: Callable[[DispatchResult], object], msg: str
) -> None:
    out = agent.handle("Heart attack in Blue Area")
    assert out.result is not None
    with pytest.raises(ValueError, match=msg):
        make(out.result)


def test_verify_outcome_catches_a_result_corrupted_after_construction(
    agent: DispatchAgent,
) -> None:
    out = agent.handle("Heart attack in Blue Area")
    assert out.result is not None
    a = out.result.assignments[0]
    object.__setattr__(out.result, "assignments", (a, a))  # white-box: bypass RI
    with pytest.raises(OutcomeError, match="twice"):
        agent.verify_outcome(out.result)


# ---------------- report ----------------


def test_report_when_no_rule_fires(agent: DispatchAgent) -> None:
    out = agent.handle("Robbery in G-9", {"type": "other"})
    assert isinstance(out, AgentOutcome)
    lines = format_report(out).splitlines()
    assert lines[1] == "Rules fired: (none)"
    assert lines[2] == "Assigned   : (none)"
