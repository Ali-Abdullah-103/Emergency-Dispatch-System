"""Tests for the 40-sentence extraction evaluation set and script (spec §7.4).

Partitions
----------
dataset    : exactly 40 well-formed JSONL records · >= 5 Roman Urdu items ·
             covers missing location, missing type, multi-type, typos, sub-sectors
evaluation : evaluate_extractor returns per-field accuracy in [0, 1] and
             exact-match rate · render_markdown includes table header & counts
"""

from __future__ import annotations

from pathlib import Path

from agent.extractor import RuleBasedExtractor
from scripts.eval_extractors import (
    DEFAULT_EVAL_PATH,
    evaluate_extractor,
    load_eval_cases,
    render_markdown,
)


def test_eval_dataset_shape_and_coverage() -> None:
    cases = load_eval_cases(DEFAULT_EVAL_PATH)
    assert len(cases) == 40
    assert len({c.id for c in cases}) == 40
    roman_urdu = [c for c in cases if "roman_urdu" in c.tags]
    assert len(roman_urdu) >= 5
    assert any("location" in c.missing for c in cases)
    assert any("type" in c.missing for c in cases)
    assert any("multi_type" in c.tags for c in cases)
    assert any("typo" in c.tags for c in cases)
    assert any("subsector" in c.tags for c in cases)


def test_rule_based_eval_runs_offline_and_renders_markdown(tmp_path: Path) -> None:
    cases = load_eval_cases(DEFAULT_EVAL_PATH)
    metrics = evaluate_extractor(RuleBasedExtractor(), cases, name="rule-based")

    assert metrics.total == 40
    assert 0.0 <= metrics.exact_match_rate <= 1.0
    assert metrics.exact_match_rate >= 0.70
    assert metrics.field_accuracy["type"] >= 0.85
    assert metrics.field_accuracy["location_name"] >= 0.90

    md = render_markdown([metrics])
    assert "| Field |" in md
    assert "rule-based" in md
    assert "Exact match" in md

    out = tmp_path / "eval.md"
    out.write_text(md, encoding="utf-8")
    assert out.exists()
