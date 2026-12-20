"""Tests for the rule-authoring assistant's gates and generator (spec §7.3, §9).

All LLM responses come from `FakeLLMClient`; no test touches the network.

Partitions
----------
GenerationReport RI : four gates in order (parse, validate, trigger, suite) ·
                      gates out of order (ValueError) · failed gate followed by
                      a non-skipped gate (ValueError) · approved with a failed
                      gate (ValueError) · attempts < 1 (ValueError)
gate 1 (parse)      : valid single rule (both parsers) · syntax error (line &
                      col reported) · two rules in one candidate · response
                      without a 'rule' string
gate 2 (validate)   : unknown capability · rule name clashing with an
                      existing rule
gate 3 (trigger)    : fires on trigger and not on non-trigger (pass) · does
                      not fire on trigger · fires on non-trigger · trigger
                      incident with an unknown field / a bad value
gate 4 (suite)      : injected runner reports errors · default regression run:
                      benign rule passes · rule changing an existing
                      scenario's hospital unit fails · rule shrinking an
                      existing scenario's search radius fails
retries             : success on attempt 1 · syntax error fed back, fixed on
                      attempt 2 · LLMError counted as a failed attempt ·
                      max_attempts exhausted (all_passed False, approved False)
prompt              : system prompt carries grammar, validator constraints and
                      3 example rules · user prompt lists existing rule names
inputs              : blank policy (ValueError) · max_attempts < 1 (ValueError)
scenarios           : every rule of dispatch_rules.edl fires in >= 1 scenario
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agent.llm.client import FakeLLMClient, LLMError
from agent.rule_generator import (
    GATE_NAMES,
    GateResult,
    GenerationReport,
    RuleGenerator,
    build_system_prompt,
    incident_facts,
    load_scenarios,
    regression_check,
    verify_candidate,
)
from dsl.ast_nodes import Program
from dsl.interpreter import plan_for
from dsl.parser import parse

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "rules" / "dispatch_rules.edl"


@pytest.fixture(scope="module")
def base() -> Program:
    return parse(RULES.read_text(encoding="utf-8"))


POLICY = (
    "For fires in commercial buildings with 3 or more floors, send a ladder "
    "truck and notify the fire chief."
)

GOOD_RULE = """RULE commercial_fire PRIORITY 65:
  WHEN incident.type == "fire" AND incident.building == "commercial"
       AND incident.floors >= 3
  DISPATCH 1 fire_truck WITH "ladder"
  WITHIN 15 km
  NOTIFY "fire_chief"
END
"""

TRIGGER: dict[str, Any] = {"type": "fire", "building": "commercial", "floors": 5}
NON_TRIGGER: dict[str, Any] = {"type": "fire", "building": "residential", "floors": 5}


def response(
    rule: object = GOOD_RULE,
    trigger: object = None,
    non_trigger: object = None,
) -> dict[str, object]:
    return {
        "rule": rule,
        "trigger_incident": TRIGGER if trigger is None else trigger,
        "non_trigger_incident": NON_TRIGGER if non_trigger is None else non_trigger,
    }


def gate(report: GenerationReport, name: str) -> GateResult:
    return next(g for g in report.gates if g.name == name)


# ---------------------------------------------------------------- ADT invariants


def _gates(*statuses: str) -> tuple[GateResult, ...]:
    return tuple(
        GateResult(i + 1, name, status, "")
        for i, (name, status) in enumerate(zip(GATE_NAMES, statuses))
    )


def test_report_all_passed_and_to_dict() -> None:
    report = GenerationReport(
        policy=POLICY,
        candidate=GOOD_RULE,
        rule_name="commercial_fire",
        trigger_incident=TRIGGER,
        non_trigger_incident=NON_TRIGGER,
        gates=_gates("passed", "passed", "passed", "passed"),
        attempts=1,
    )
    assert report.all_passed and not report.approved
    data = report.to_dict()
    assert data["rule_name"] == "commercial_fire"
    assert [g["name"] for g in data["gates"]] == list(GATE_NAMES)
    assert data["all_passed"] is True


def test_report_rejects_gates_out_of_order() -> None:
    gates = tuple(reversed(_gates("passed", "passed", "passed", "passed")))
    with pytest.raises(ValueError):
        GenerationReport(POLICY, GOOD_RULE, "x", None, None, gates, 1)


def test_report_rejects_gate_run_after_failure() -> None:
    with pytest.raises(ValueError):
        GenerationReport(
            POLICY,
            GOOD_RULE,
            None,
            None,
            None,
            _gates("failed", "passed", "skipped", "skipped"),
            1,
        )


def test_report_rejects_approved_without_all_gates() -> None:
    with pytest.raises(ValueError):
        GenerationReport(
            POLICY,
            GOOD_RULE,
            "x",
            None,
            None,
            _gates("passed", "failed", "skipped", "skipped"),
            1,
            approved=True,
        )


def test_report_rejects_zero_attempts() -> None:
    with pytest.raises(ValueError):
        GenerationReport(
            POLICY,
            GOOD_RULE,
            "x",
            None,
            None,
            _gates("passed", "passed", "passed", "passed"),
            0,
        )


# ---------------------------------------------------------------- happy path + prompt


def test_good_rule_passes_all_gates_on_first_attempt(base: Program) -> None:
    fake = FakeLLMClient([response()])
    report = RuleGenerator(fake).generate(POLICY, base)

    assert report.all_passed
    assert report.approved is False  # never auto-approves
    assert report.attempts == 1
    assert report.rule_name == "commercial_fire"
    assert [g.status for g in report.gates] == ["passed"] * 4
    assert report.trigger_incident is not None
    assert report.trigger_incident["building"] == "commercial"
    assert len(fake.calls) == 1


def test_prompts_carry_grammar_constraints_examples_and_names(base: Program) -> None:
    system = build_system_prompt()
    assert "RULE" in system and "DISPATCH" in system and "MATCHES" in system
    assert "armed_response" in system  # validator capability table
    assert "trauma" in system  # hospital units
    assert system.count("RULE ") >= 3  # three example rules

    fake = FakeLLMClient([response()])
    RuleGenerator(fake).generate(POLICY, base)
    call = fake.calls[0]
    assert POLICY in call.user
    assert "fire_highrise" in call.user  # existing names to avoid
    assert call.schema["required"] == [
        "rule",
        "trigger_incident",
        "non_trigger_incident",
    ]


# ---------------------------------------------------------------- gate 1: parse


def test_syntax_error_is_fed_back_and_fixed_on_retry(base: Program) -> None:
    broken = 'RULE commercial_fire PRIORITY 65\n  WHEN incident.type == "fire"\nEND\n'
    fake = FakeLLMClient([response(rule=broken), response()])
    report = RuleGenerator(fake).generate(POLICY, base)

    assert report.all_passed
    assert report.attempts == 2
    retry_prompt = fake.calls[1].user
    assert "parse" in retry_prompt
    assert "line 2, col 3" in retry_prompt
    assert broken.strip() in retry_prompt


def test_syntax_error_reports_line_and_col_and_skips_later_gates(base: Program) -> None:
    broken = 'RULE commercial_fire PRIORITY 65\n  WHEN incident.type == "fire"\nEND\n'
    gates, name = verify_candidate(broken, TRIGGER, NON_TRIGGER, base)
    assert name is None
    assert gates[0].status == "failed"
    assert "line 2, col 3" in gates[0].detail
    assert [g.status for g in gates[1:]] == ["skipped"] * 3


def test_two_rules_in_one_candidate_fail_parse(base: Program) -> None:
    two = GOOD_RULE + GOOD_RULE.replace("commercial_fire", "other_fire")
    gates, _ = verify_candidate(two, TRIGGER, NON_TRIGGER, base)
    assert gates[0].status == "failed"
    assert "exactly one" in gates[0].detail


def test_response_without_rule_string_fails_parse(base: Program) -> None:
    fake = FakeLLMClient([response(rule=42)])
    report = RuleGenerator(fake, max_attempts=1).generate(POLICY, base)
    assert gate(report, "parse").status == "failed"
    assert "rule" in gate(report, "parse").detail
    assert not report.all_passed


# ---------------------------------------------------------------- gate 2: validate


def test_unknown_capability_fails_validation(base: Program) -> None:
    bad = GOOD_RULE.replace('"ladder"', '"wings"')
    gates, _ = verify_candidate(bad, TRIGGER, NON_TRIGGER, base)
    assert gates[0].status == "passed"
    assert gates[1].status == "failed"
    assert "wings" in gates[1].detail
    assert [g.status for g in gates[2:]] == ["skipped"] * 2


def test_name_clash_with_existing_rule_fails_validation(base: Program) -> None:
    clash = GOOD_RULE.replace("commercial_fire", "fire_highrise")
    gates, _ = verify_candidate(clash, TRIGGER, NON_TRIGGER, base)
    assert gates[1].status == "failed"
    assert "duplicate rule name" in gates[1].detail


# ---------------------------------------------------------------- gate 3: trigger test


def test_rule_not_firing_on_trigger_fails(base: Program) -> None:
    gates, _ = verify_candidate(
        GOOD_RULE,
        {"type": "fire", "building": "commercial", "floors": 1},
        NON_TRIGGER,
        base,
    )
    assert gates[2].status == "failed"
    assert "did not fire" in gates[2].detail
    assert gates[3].status == "skipped"


def test_rule_firing_on_non_trigger_fails(base: Program) -> None:
    gates, _ = verify_candidate(GOOD_RULE, TRIGGER, TRIGGER, base)
    assert gates[2].status == "failed"
    assert "non_trigger_incident" in gates[2].detail


@pytest.mark.parametrize(
    "bad_incident",
    [
        {"type": "fire", "colour": "red"},  # unknown field
        {"type": "volcano"},  # value outside the enum
        {"type": "fire", "injured": -1},  # violates the Incident RI
        "not an object",
    ],
)
def test_invalid_test_incident_fails_trigger_gate(
    base: Program, bad_incident: object
) -> None:
    gates, _ = verify_candidate(GOOD_RULE, bad_incident, NON_TRIGGER, base)
    assert gates[2].status == "failed"
    assert "trigger_incident" in gates[2].detail


def test_incident_facts_fills_location_defaults() -> None:
    facts = incident_facts({"type": "fire", "floors": 5})
    assert facts["type"] == "fire" and facts["floors"] == 5
    assert isinstance(facts["lat"], float) and isinstance(facts["lon"], float)
    assert "location_name" not in facts  # as_facts() drops it


# ---------------------------------------------------------------- gate 4: suite


def test_failing_suite_runner_fails_gate_4(base: Program) -> None:
    def failing(_base: Program, _merged: Program) -> list[str]:
        return ["scenario 'x': boom"]

    gates, _ = verify_candidate(
        GOOD_RULE, TRIGGER, NON_TRIGGER, base, suite_runner=failing
    )
    assert [g.status for g in gates[:3]] == ["passed"] * 3
    assert gates[3].status == "failed"
    assert "boom" in gates[3].detail


def test_default_regression_passes_benign_rule(base: Program) -> None:
    merged = Program(base.rules + parse(GOOD_RULE).rules)
    assert regression_check(base, merged) == []


def test_regression_fails_when_hospital_unit_changes(base: Program) -> None:
    hijack = """RULE medical_general PRIORITY 95:
  WHEN incident.type == "medical"
  DISPATCH 1 ambulance WITH "BLS"
  WITHIN 8 km
  ROUTE TO hospital WITH unit "general"
END
"""
    merged = Program(base.rules + parse(hijack).rules)
    errors = regression_check(base, merged)
    assert any("cardiac arrest" in e and "hospital unit" in e for e in errors)


def test_regression_fails_when_search_radius_shrinks(base: Program) -> None:
    tiny = """RULE tiny_fire PRIORITY 5:
  WHEN incident.type == "fire"
  DISPATCH 1 fire_truck
  WITHIN 2 km
END
"""
    merged = Program(base.rules + parse(tiny).rules)
    errors = regression_check(base, merged)
    assert any("radius" in e for e in errors)


def test_every_existing_rule_fires_in_some_scenario(base: Program) -> None:
    fired: set[str] = set()
    for scenario in load_scenarios():
        fired.update(plan_for(base, dict(scenario["incident"])).fired_rules)
    assert fired == {r.name for r in base.rules}


# ---------------------------------------------------------------- retries / exhaustion


def test_llm_error_counts_as_failed_attempt(base: Program) -> None:
    fake = FakeLLMClient([LLMError("timeout"), response()])
    report = RuleGenerator(fake).generate(POLICY, base)
    assert report.all_passed and report.attempts == 2
    assert "timeout" in fake.calls[1].user


def test_three_failed_attempts_leave_report_not_approvable(base: Program) -> None:
    clash = GOOD_RULE.replace("commercial_fire", "fire_highrise")
    fake = FakeLLMClient([response(rule=clash)] * 3)
    report = RuleGenerator(fake).generate(POLICY, base)
    assert report.attempts == 3
    assert not report.all_passed
    assert report.approved is False
    assert gate(report, "validate").status == "failed"
    assert len(fake.calls) == 3


def test_blank_policy_and_bad_max_attempts_raise(base: Program) -> None:
    with pytest.raises(ValueError):
        RuleGenerator(FakeLLMClient([])).generate("   ", base)
    with pytest.raises(ValueError):
        RuleGenerator(FakeLLMClient([]), max_attempts=0)
