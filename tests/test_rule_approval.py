"""Tests for loading several rule files, live reload, the generation audit
trail and human approval (spec §7.3, §8).

Partitions
----------
load_rule_program : one file · base + empty approved file (skipped) · base +
                    approved file with a rule (line numbers per file) · missing
                    file (FileNotFoundError)
from_files        : valid files (13 rules) · same rule name in two files
                    (RuleSetInvalid)
reload_program    : valid program swaps rules · invalid program raises and
                    keeps the old rules
audit trail       : save failed report (status failed) · save passing report
                    (status ready, id assigned) · get unknown id (None)
approve           : passing report -> appended to approved file,
                    dispatch_rules.edl byte-identical, engine reloaded (new rule
                    fires), row approved, rule_approved event · second approve
                    (conflict) · failed report (conflict) · unknown id (not
                    found) · rule no longer valid at approve time (conflict,
                    file unchanged)
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from agent.rule_generator import (
    GATE_NAMES,
    GateResult,
    GenerationReport,
)
from dsl.db import init_db
from dsl.engine import DispatchEngine, RuleSetInvalid, load_rule_program
from dsl.parser import parse
from runtime.events import EventBus
from runtime.rule_store import (
    ApprovalConflict,
    GenerationNotFound,
    approve_generation,
    get_generation,
    save_generation,
)

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "rules" / "dispatch_rules.edl"

NEW_RULE = """RULE commercial_fire PRIORITY 65:
  WHEN incident.type == "fire" AND incident.building == "commercial"
       AND incident.floors >= 3
  DISPATCH 1 fire_truck WITH "ladder"
  WITHIN 15 km
  NOTIFY "fire_chief"
END
"""

TRIGGER = {"type": "fire", "building": "commercial", "floors": 5}
NON_TRIGGER = {"type": "fire", "building": "residential", "floors": 5}
TRIGGER_FACTS = {
    "type": "fire",
    "building": "commercial",
    "floors": 5,
    "description": "Fire in an office plaza",
    "lat": 33.7100,
    "lon": 73.0550,
}


def report(candidate: str = NEW_RULE, *, passed: bool = True) -> GenerationReport:
    statuses = ["passed"] * 4 if passed else ["passed", "failed", "skipped", "skipped"]
    return GenerationReport(
        policy="Ladder truck for commercial fires with 3+ floors",
        candidate=candidate,
        rule_name="commercial_fire" if passed else None,
        trigger_incident=TRIGGER,
        non_trigger_incident=NON_TRIGGER,
        gates=tuple(
            GateResult(i + 1, name, status, "")
            for i, (name, status) in enumerate(zip(GATE_NAMES, statuses))
        ),
        attempts=1,
    )


@pytest.fixture
def setup(tmp_path: Path) -> tuple[str, Path, Path, DispatchEngine, EventBus]:
    rules = tmp_path / "dispatch_rules.edl"
    shutil.copyfile(RULES, rules)
    approved = tmp_path / "approved_generated.edl"
    approved.write_text("", encoding="utf-8")
    db = str(tmp_path / "rules.db")
    init_db(db)
    bus = EventBus()
    engine = DispatchEngine.from_files([rules, approved], db, bus=bus)
    return db, rules, approved, engine, bus


# ---------------------------------------------------------------- loading


def test_load_single_file() -> None:
    assert len(load_rule_program([RULES]).rules) == 12


def test_empty_approved_file_is_skipped(tmp_path: Path) -> None:
    empty = tmp_path / "approved.edl"
    empty.write_text("\n# nothing yet\n", encoding="utf-8")
    assert len(load_rule_program([RULES, empty]).rules) == 12


def test_approved_rules_keep_their_own_line_numbers(tmp_path: Path) -> None:
    approved = tmp_path / "approved.edl"
    approved.write_text("# header\n" + NEW_RULE, encoding="utf-8")
    program = load_rule_program([RULES, approved])
    assert len(program.rules) == 13
    assert program.rules[-1].name == "commercial_fire"
    assert program.rules[-1].line == 2


def test_missing_rule_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_rule_program([RULES, tmp_path / "nope.edl"])


def test_from_files_rejects_name_clash_across_files(tmp_path: Path) -> None:
    approved = tmp_path / "approved.edl"
    approved.write_text(
        NEW_RULE.replace("commercial_fire", "burn_victims"), encoding="utf-8"
    )
    db = str(tmp_path / "x.db")
    init_db(db)
    with pytest.raises(RuleSetInvalid):
        DispatchEngine.from_files([RULES, approved], db, bus=EventBus())


def test_reload_program_swaps_rules(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    _, _, _, engine, _ = setup
    merged = load_rule_program([RULES])
    merged = type(merged)(merged.rules + parse(NEW_RULE).rules)
    engine.reload_program(merged)
    assert len(engine.program.rules) == 13
    assert "commercial_fire" in engine.handle(dict(TRIGGER_FACTS)).plan.fired_rules


def test_reload_invalid_program_keeps_old_rules(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    _, _, _, engine, _ = setup
    old = engine.program
    bad = type(old)(
        old.rules + parse(NEW_RULE.replace("commercial_fire", "burn_victims")).rules
    )
    with pytest.raises(RuleSetInvalid):
        engine.reload_program(bad)
    assert engine.program is old


# ---------------------------------------------------------------- audit trail


def test_save_and_get_generation(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    db, *_ = setup
    failed = save_generation(db, report(passed=False))
    ready = save_generation(db, report())
    assert failed.generation_id is not None and ready.generation_id is not None
    assert ready.generation_id > failed.generation_id

    stored_failed = get_generation(db, failed.generation_id)
    stored_ready = get_generation(db, ready.generation_id)
    assert stored_failed is not None and stored_failed.status == "failed"
    assert stored_ready is not None and stored_ready.status == "ready"
    assert stored_ready.candidate == NEW_RULE
    assert stored_ready.report["generation_id"] == ready.generation_id
    assert get_generation(db, 9999) is None


# ---------------------------------------------------------------- approve


def test_approve_appends_reloads_marks_and_publishes(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    db, rules, approved, engine, bus = setup
    rules_before = rules.read_bytes()
    gen = save_generation(db, report())
    assert gen.generation_id is not None

    with bus.subscribe() as sub:
        result = approve_generation(
            db,
            gen.generation_id,
            engine=engine,
            base_rules_path=rules,
            approved_path=approved,
        )
        events = sub.drain()

    assert result.rule_name == "commercial_fire"
    assert result.rules_loaded == 13
    assert rules.read_bytes() == rules_before  # never edits dispatch_rules.edl
    text = approved.read_text(encoding="utf-8")
    assert "RULE commercial_fire" in text
    assert len(load_rule_program([approved]).rules) == 1

    assert len(engine.program.rules) == 13
    assert "commercial_fire" in engine.handle(dict(TRIGGER_FACTS)).plan.fired_rules

    stored = get_generation(db, gen.generation_id)
    assert stored is not None and stored.status == "approved"
    assert stored.report["approved"] is True

    kinds = [e.kind for e in events]
    assert "rule_approved" in kinds
    approved_event = next(e for e in events if e.kind == "rule_approved")
    assert approved_event.data["rule"] == "commercial_fire"
    assert approved_event.data["generation_id"] == gen.generation_id


def test_approve_twice_is_a_conflict(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    db, rules, approved, engine, _ = setup
    gen = save_generation(db, report())
    assert gen.generation_id is not None
    approve_generation(
        db,
        gen.generation_id,
        engine=engine,
        base_rules_path=rules,
        approved_path=approved,
    )
    with pytest.raises(ApprovalConflict):
        approve_generation(
            db,
            gen.generation_id,
            engine=engine,
            base_rules_path=rules,
            approved_path=approved,
        )
    assert approved.read_text(encoding="utf-8").count("RULE commercial_fire") == 1


def test_approve_failed_report_is_a_conflict(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    db, rules, approved, engine, _ = setup
    gen = save_generation(db, report(passed=False))
    assert gen.generation_id is not None
    with pytest.raises(ApprovalConflict):
        approve_generation(
            db,
            gen.generation_id,
            engine=engine,
            base_rules_path=rules,
            approved_path=approved,
        )
    assert approved.read_text(encoding="utf-8") == ""
    assert len(engine.program.rules) == 12


def test_approve_unknown_id_is_not_found(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    db, rules, approved, engine, _ = setup
    with pytest.raises(GenerationNotFound):
        approve_generation(
            db, 404, engine=engine, base_rules_path=rules, approved_path=approved
        )


def test_approve_rechecks_against_current_rules(
    setup: tuple[str, Path, Path, DispatchEngine, EventBus],
) -> None:
    """Two generations with the same rule name: once the first is approved the
    second clashes (gate 2) and is refused without touching the file."""
    db, rules, approved, engine, _ = setup
    first = save_generation(db, report())
    second = save_generation(db, report())
    assert first.generation_id is not None and second.generation_id is not None
    approve_generation(
        db,
        first.generation_id,
        engine=engine,
        base_rules_path=rules,
        approved_path=approved,
    )
    text_after_first = approved.read_text(encoding="utf-8")

    with pytest.raises(ApprovalConflict, match="duplicate rule name"):
        approve_generation(
            db,
            second.generation_id,
            engine=engine,
            base_rules_path=rules,
            approved_path=approved,
        )
    assert approved.read_text(encoding="utf-8") == text_after_first
    assert len(engine.program.rules) == 13
    stored = get_generation(db, second.generation_id)
    assert stored is not None and stored.status == "ready"
