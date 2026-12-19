"""Black-box tests for RuleBasedExtractor (PROJECT_SPEC.md §6.2).

Partitions
----------
text (pre)    : 1 char · 1000 chars · empty / whitespace · 1001 chars
incident type : single type · multiple types (conflict order) · no type
numbers       : digits · number words · "someone/a man is injured" · none
injured       : 0 (explicit "no one injured") · 1–2 · 3–9 · ≥ 10
                (thresholds of rules accident_minor/accident_major 2|3 and
                mass_casualty 9|10)
floors        : absent · 1–10 · 11+ (fire_highrise threshold 10|11) ·
                ordinal digits ("14th floor") · "N-storey" · "floor N"
location      : sector · sector with sub-sector (G-9/2) · landmark · alias ·
                no location · two places (earliest wins)
severity      : low word · high word · both (high wins) · none
evidence      : every extracted field has a span; span text == input slice
"""

from typing import Any

import pytest

from agent.extractor import (
    TYPE_PRIORITY,
    Evidence,
    ExtractionResult,
    Extractor,
    RuleBasedExtractor,
)
from agent.gazetteer import lookup_name

X = RuleBasedExtractor()

SPEC_SENTENCE = "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped"


def expect(location: str | None = None, **fields: Any) -> dict[str, Any]:
    """Expected `fields` mapping; `location` is resolved through the gazetteer."""
    if location is not None:
        place = lookup_name(location)
        assert place is not None, location
        fields.update(lat=place.lat, lon=place.lon, location_name=place.name)
    return fields


def evidence_for(result: ExtractionResult, field: str) -> list[Evidence]:
    return [e for e in result.evidence if e.field == field]


# ---------------- acceptance: the §1.1 sentence ----------------


def test_spec_sentence_extracts_exactly_as_shown() -> None:
    r = X.extract(SPEC_SENTENCE)
    assert dict(r.fields) == {
        "type": "fire",
        "floors": 14,
        "injured": 2,
        "trapped": True,
        "lat": 33.7100,
        "lon": 73.0550,
        "location_name": "Blue Area",
    }
    assert r.missing == ()
    assert r.source == "rules"


def test_spec_sentence_evidence_spans() -> None:
    r = X.extract(SPEC_SENTENCE)
    spans = {(e.field, e.text) for e in r.evidence}
    assert spans == {
        ("type", "Fire"),
        ("floors", "14th floor"),
        ("injured", "2 people injured"),
        ("trapped", "trapped"),
        ("location", "Blue Area"),
    }


# ---------------- acceptance: 10 hand-written sentences ----------------

HAND_WRITTEN = [
    (
        "Man collapsed with chest pain at Centaurus Mall, he is not breathing",
        expect("Centaurus", type="medical", condition="cardiac", building="commercial"),
    ),
    (
        "Car crash near G-10, three people injured and the driver is trapped",
        expect("G-10", type="accident", injured=3, trapped=True),
    ),
    (
        "Armed robbery at a jewellery shop in F-7 markaz, shopkeeper was shot",
        expect("F-7", type="crime", armed=True, building="commercial"),
    ),
    (
        "Chemical spill at a factory in I-9/2, 12 workers hurt",
        expect(
            "I-9/2",
            type="chemical",
            hazmat=True,
            building="industrial",
            injured=12,
        ),
    ),
    (
        "Smoke coming out of a house in G-9, family of four inside",
        expect("G-9", type="fire", building="residential"),
    ),
    (
        "Minor accident near Zero Point, one person hurt",
        expect("Zero Point", type="accident", severity="low", injured=1),
    ),
    (
        "Huge blaze in a 20-storey plaza in Blue Area, several people trapped",
        expect(
            "Blue Area", type="fire", floors=20, building="commercial", trapped=True
        ),
    ),
    (
        "Elderly woman fainted at her home in f-10 and is unconscious",
        expect("F-10", type="medical", building="residential"),
    ),
    (
        "Stabbing outside Aabpara market, a man is injured",
        expect("Aabpara", type="crime", armed=True, injured=1, building="commercial"),
    ),
    (
        "Bus overturned near Bahria Town, ten casualties, several serious",
        expect("Bahria Town", type="accident", injured=10, severity="high"),
    ),
]


@pytest.mark.parametrize("text, expected", HAND_WRITTEN)
def test_hand_written_sentences(text: str, expected: dict[str, Any]) -> None:
    r = X.extract(text)
    assert dict(r.fields) == expected
    assert r.missing == ()


@pytest.mark.parametrize("text, _", HAND_WRITTEN + [(SPEC_SENTENCE, None)])
def test_every_evidence_span_is_the_matching_slice_of_the_input(
    text: str, _: object
) -> None:
    r = X.extract(text)
    for e in r.evidence:
        assert 0 <= e.start < e.end <= len(text)
        assert text[e.start : e.end] == e.text
    covered = {e.field for e in r.evidence}
    for name in r.fields:
        key = "location" if name in ("lat", "lon", "location_name") else name
        assert key in covered, name


# ---------------- incident type and conflict order ----------------


def test_type_priority_is_the_documented_order() -> None:
    assert TYPE_PRIORITY == (
        "chemical",
        "fire",
        "armed_crime",
        "accident",
        "medical",
        "crime",
    )


@pytest.mark.parametrize(
    "text, expected_type",
    [
        ("Fire broke out after a fuel spill in G-9", "chemical"),
        ("Car crash caused a fire in G-9", "fire"),
        ("Shooting after a car crash in G-9", "crime"),  # armed crime > accident
        ("Car crash in G-9, driver unconscious", "accident"),
        ("Theft in G-9, shop owner fainted", "medical"),  # medical > unarmed crime
        ("Robbery in G-9", "crime"),
        ("Man waving a pistol in G-9", "crime"),  # armed alone implies crime
        ("Gas leak in G-9, two people collapsed", "chemical"),
    ],
)
def test_type_conflict_resolution(text: str, expected_type: str) -> None:
    assert X.extract(text).fields["type"] == expected_type


def test_type_evidence_is_from_the_winning_type_only() -> None:
    r = X.extract("Car crash caused a fire in G-9")
    assert [e.text for e in evidence_for(r, "type")] == ["fire"]


def test_chemical_sets_hazmat_with_evidence() -> None:
    r = X.extract("Strong smell of gas leaking near G-9 market")
    assert r.fields["type"] == "chemical" and r.fields["hazmat"] is True
    assert [e.text for e in evidence_for(r, "hazmat")] == ["gas leak"]


def test_no_type_is_reported_missing() -> None:
    r = X.extract("Please send someone to G-9 quickly")
    assert "type" not in r.fields
    assert r.missing == ("type",)


# ---------------- numbers ----------------


@pytest.mark.parametrize(
    "text, injured",
    [
        ("Crash in G-9, no one injured", 0),
        ("Crash in G-9, no injuries", 0),
        ("Crash in G-9, someone is injured", 1),
        ("Crash in G-9, a woman was hurt", 1),
        ("Crash in G-9, 2 people injured", 2),
        ("Crash in G-9, two passengers injured", 2),
        ("Crash in G-9, 3 casualties", 3),
        ("Crash in G-9, nine people were injured", 9),
        ("Crash in G-9, 10 victims", 10),
        ("Crash in G-9, 2 injured here and 5 injured there", 5),  # max, not sum
    ],
)
def test_injured_partitions(text: str, injured: int) -> None:
    assert X.extract(text).fields["injured"] == injured


@pytest.mark.parametrize(
    "text",
    [
        "Crash in G-9",
        "Crash in G-9, 5 people trapped",  # count without an injury word
        "Fire in G-9, family of four inside",
    ],
)
def test_no_injury_count_means_field_absent(text: str) -> None:
    assert "injured" not in X.extract(text).fields


@pytest.mark.parametrize(
    "text, floors",
    [
        ("Fire in G-9 on the 1st floor", 1),
        ("Fire in G-9 on the 10th floor", 10),
        ("Fire in G-9 on the 11th floor", 11),
        ("Fire in G-9 on floor 3", 3),
        ("Fire in a 25 storey tower in G-9", 25),
        ("Fire in a 12-story building in G-9", 12),
        ("Fire on the fifth floor in G-9", 5),
    ],
)
def test_floor_partitions(text: str, floors: int) -> None:
    assert X.extract(text).fields["floors"] == floors


def test_floors_absent_and_zero_rejected() -> None:
    assert "floors" not in X.extract("Fire in G-9").fields
    assert "floors" not in X.extract("Fire in G-9 on the 0th floor").fields


# ---------------- other fields ----------------


@pytest.mark.parametrize(
    "text, severity",
    [
        ("Minor fire in G-9", "low"),
        ("Critical fire in G-9", "high"),
        ("Moderate fire in G-9", "medium"),
        ("Minor fire in G-9, one person critical", "high"),
    ],
)
def test_severity(text: str, severity: str) -> None:
    assert X.extract(text).fields["severity"] == severity


@pytest.mark.parametrize(
    "text, condition",
    [
        ("Heart attack in G-9", "cardiac"),
        ("Man in G-9 is not breathing", "cardiac"),
        ("Child choking in G-9, difficulty breathing", "breathing"),
        ("Fire in G-9, cook has severe burns", "burns"),
        ("Crash in G-9, rider bleeding heavily", "trauma"),
    ],
)
def test_condition(text: str, condition: str) -> None:
    assert X.extract(text).fields["condition"] == condition


def test_first_building_word_wins() -> None:
    r = X.extract("Fire in a warehouse behind the mall in G-9")
    assert r.fields["building"] == "industrial"


# ---------------- location ----------------


@pytest.mark.parametrize(
    "text, location",
    [
        ("Fire in G-9", "G-9"),
        ("Fire in g9", "G-9"),
        ("Fire in G 11", "G-11"),
        ("Fire in G-9/2", "G-9/2"),
        ("Fire near Faisal Masjid", "Faisal Mosque"),  # alias
        ("Fire in Saddar", "Saddar RWP"),
        ("Fire at Centaurus Mall in F-8", "Centaurus"),  # earliest place wins
        ("Fire in F-8 near the Centaurus", "F-8"),
    ],
)
def test_location(text: str, location: str) -> None:
    place = lookup_name(location)
    assert place is not None
    r = X.extract(text)
    assert (r.fields["location_name"], r.fields["lat"], r.fields["lon"]) == (
        place.name,
        place.lat,
        place.lon,
    )


@pytest.mark.parametrize("text", ["Fire in a building", "Fire in G-99", "Fire in Z-9"])
def test_no_location_is_reported_missing(text: str) -> None:
    r = X.extract(text)
    assert r.missing == ("location",)
    assert not {"lat", "lon", "location_name"} & set(r.fields)


def test_nothing_found_reports_both_missing() -> None:
    r = X.extract("Hello?")
    assert dict(r.fields) == {} and r.missing == ("type", "location")


# ---------------- preconditions and ADT ----------------


@pytest.mark.parametrize("text", ["", "   ", "x" * 1001])
def test_precondition_violations_raise(text: str) -> None:
    with pytest.raises(ValueError):
        X.extract(text)


def test_boundary_lengths_are_accepted() -> None:
    assert X.extract("x").missing == ("type", "location")
    assert X.extract("Fire in G-9. " + "x" * 987).fields["type"] == "fire"


def test_result_is_immutable() -> None:
    r = X.extract(SPEC_SENTENCE)
    with pytest.raises(TypeError):
        r.fields["type"] = "crime"  # type: ignore[index]


def test_extraction_result_rep_invariant() -> None:
    ev = Evidence("type", "fire", 0, 4, "Fire")
    with pytest.raises(ValueError, match="no evidence"):
        ExtractionResult({"type": "fire", "floors": 3}, ("location",), (ev,), "rules")
    with pytest.raises(ValueError, match="both"):
        ExtractionResult({"type": "fire"}, ("type", "location"), (ev,), "rules")
    with pytest.raises(ValueError, match="floors"):
        ExtractionResult({"floors": 0}, ("type", "location"), (), "rules")


def test_rule_based_extractor_satisfies_the_protocol() -> None:
    extractor: Extractor = RuleBasedExtractor()
    assert extractor.extract("Fire in G-9").fields["type"] == "fire"
