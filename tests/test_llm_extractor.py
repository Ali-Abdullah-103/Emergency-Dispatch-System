"""Tests for LLMExtractor (agent/llm_extractor.py, spec §7.2).

Partitions
----------
precondition : blank text -> ValueError · text > 1000 chars -> ValueError
1st attempt  : valid complete incident (source="llm") · location_name resolved
               via gazetteer when lat/lon omitted · missing required field
               (e.g. missing=["location"])
retry        : invalid field value -> error fed back -> succeeds on 2nd attempt
               · bad evidence span -> error fed back -> succeeds on 2nd attempt
               · LLMError -> retried -> succeeds on 2nd attempt
fallback     : 3 consecutive failures -> falls back to RuleBasedExtractor
               with source="llm->rules-fallback"
"""

from __future__ import annotations

import pytest

from agent.llm.client import FakeLLMClient, LLMError
from agent.llm_extractor import LLMExtractor

SPEC_SENTENCE = "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped"


def _valid_spec_response() -> dict[str, object]:
    return {
        "fields": {
            "type": "fire",
            "floors": 14,
            "injured": 2,
            "trapped": True,
            "location_name": "Blue Area",
        },
        "evidence": [
            {"field": "type", "value": "fire", "text": "Fire"},
            {"field": "floors", "value": 14, "text": "14th floor"},
            {"field": "location", "value": "Blue Area", "text": "Blue Area"},
            {"field": "injured", "value": 2, "text": "2 people injured"},
            {"field": "trapped", "value": True, "text": "trapped"},
        ],
    }


@pytest.mark.parametrize("bad_text", ["", "   ", "a" * 1001])
def test_extract_rejects_invalid_text(bad_text: str) -> None:
    extractor = LLMExtractor(FakeLLMClient([]))
    with pytest.raises(ValueError):
        extractor.extract(bad_text)


def test_extract_valid_first_attempt_resolves_gazetteer() -> None:
    fake = FakeLLMClient([_valid_spec_response()])
    extractor = LLMExtractor(fake)

    result = extractor.extract(SPEC_SENTENCE)
    assert result.source == "llm"
    assert result.missing == ()
    assert result.fields["type"] == "fire"
    assert result.fields["floors"] == 14
    assert result.fields["injured"] == 2
    assert result.fields["trapped"] is True
    assert result.fields["location_name"] == "Blue Area"
    assert result.fields["lat"] == pytest.approx(33.7100)
    assert result.fields["lon"] == pytest.approx(73.0550)
    assert extractor.attempts == 1
    assert extractor.fallbacks == 0


def test_extract_missing_location_is_valid() -> None:
    fake = FakeLLMClient(
        [
            {
                "fields": {"type": "accident", "injured": 3},
                "evidence": [
                    {"field": "type", "value": "accident", "text": "crash"},
                    {"field": "injured", "value": 3, "text": "3 injured"},
                ],
            }
        ]
    )
    extractor = LLMExtractor(fake)
    result = extractor.extract("Car crash, 3 injured")
    assert result.source == "llm"
    assert result.missing == ("location",)
    assert result.fields["type"] == "accident"
    assert result.fields["injured"] == 3


def test_extract_retries_after_validation_error_and_feeds_errors_back() -> None:
    bad_type: dict[str, object] = {
        "fields": {"type": "meteor_strike", "location_name": "Blue Area"},
        "evidence": [
            {"field": "type", "value": "meteor_strike", "text": "Fire"},
            {"field": "location", "value": "Blue Area", "text": "Blue Area"},
        ],
    }
    fake = FakeLLMClient([bad_type, _valid_spec_response()])
    extractor = LLMExtractor(fake)

    result = extractor.extract(SPEC_SENTENCE)
    assert result.source == "llm"
    assert len(fake.calls) == 2
    assert "meteor_strike" in fake.calls[1].user
    assert extractor.attempts == 2
    assert extractor.fallbacks == 0


def test_extract_retries_after_missing_evidence_span() -> None:
    bad_span: dict[str, object] = {
        "fields": {"type": "fire", "location_name": "Blue Area"},
        "evidence": [
            {"field": "type", "value": "fire", "text": "not in text"},
            {"field": "location", "value": "Blue Area", "text": "Blue Area"},
        ],
    }
    fake = FakeLLMClient([bad_span, _valid_spec_response()])
    extractor = LLMExtractor(fake)

    result = extractor.extract(SPEC_SENTENCE)
    assert result.source == "llm"
    assert len(fake.calls) == 2
    assert "evidence" in fake.calls[1].user.lower()


def test_extract_retries_after_llm_error() -> None:
    fake = FakeLLMClient([LLMError("temporary 503"), _valid_spec_response()])
    extractor = LLMExtractor(fake)

    result = extractor.extract(SPEC_SENTENCE)
    assert result.source == "llm"
    assert len(fake.calls) == 2
    assert "503" in fake.calls[1].user


def test_extract_falls_back_to_rules_after_three_failures() -> None:
    fake = FakeLLMClient(
        [
            LLMError("fail 1"),
            {"fields": {"type": "invalid"}, "evidence": []},
            {"fields": {"location_name": "Nowhere"}, "evidence": []},
        ]
    )
    extractor = LLMExtractor(fake)

    result = extractor.extract(SPEC_SENTENCE)
    assert result.source == "llm->rules-fallback"
    assert result.missing == ()
    assert result.fields["type"] == "fire"
    assert result.fields["floors"] == 14
    assert result.fields["injured"] == 2
    assert result.fields["location_name"] == "Blue Area"
    assert len(fake.calls) == 3
    assert extractor.attempts == 3
    assert extractor.fallbacks == 1
