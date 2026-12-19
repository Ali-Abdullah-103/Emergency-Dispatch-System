"""Tests for the Incident ADT (PROJECT_SPEC.md §6.1).

Partitions
----------
type        : each allowed value · unknown value · wrong Python type
description : 1 char · 1000 chars · empty · whitespace only · 1001 chars
lat / lon   : interior · exactly ±90 / ±180 · just beyond · NaN · bool
injured     : 0 · positive · negative · bool (not an int here) · float
floors      : None · 1 · > 1 · 0 · negative
enums       : None · each allowed value · unknown value
flags       : True / False · non-bool truthy value (1)
as_facts    : keys ⊆ dsl.validator.INCIDENT_SCHEMA · every schema field representable
              · None-valued fields omitted · values type-compatible with schema
from_mapping: complete mapping · unknown key · missing required key · wrong type
mutability  : assignment to a field raises
summary     : only reported (non-default) fields shown, fixed order
"""

import dataclasses
import math
from typing import Any

import pytest

from agent.incident import (
    BUILDINGS,
    CONDITIONS,
    SEVERITIES,
    TYPES,
    Incident,
)
from dsl.validator import INCIDENT_SCHEMA

BASE: dict[str, Any] = {
    "type": "fire",
    "description": "Fire in Blue Area",
    "lat": 33.71,
    "lon": 73.055,
    "location_name": "Blue Area",
}


def make(**changes: Any) -> Incident:
    return Incident(**{**BASE, **changes})


# ---------------- rep invariant: valid partitions ----------------


@pytest.mark.parametrize("t", TYPES)
def test_every_allowed_type_is_accepted(t: str) -> None:
    assert make(type=t).type == t


@pytest.mark.parametrize(
    "changes",
    [
        {"description": "x"},
        {"description": "x" * 1000},
        {"lat": 90.0, "lon": 180.0},
        {"lat": -90.0, "lon": -180.0},
        {"lat": 33, "lon": 73},  # ints are valid coordinates
        {"injured": 0},
        {"injured": 25},
        {"floors": None},
        {"floors": 1},
        {"floors": 40},
        {"armed": True, "hazmat": True, "trapped": True},
    ],
)
def test_valid_partitions_construct(changes: dict[str, Any]) -> None:
    inc = make(**changes)
    for k, v in changes.items():
        assert getattr(inc, k) == v


@pytest.mark.parametrize(
    "name, values",
    [("building", BUILDINGS), ("condition", CONDITIONS), ("severity", SEVERITIES)],
)
def test_every_allowed_enum_value_is_accepted(
    name: str, values: tuple[str, ...]
) -> None:
    for v in (None, *values):
        assert getattr(make(**{name: v}), name) == v


# ---------------- rep invariant: invalid partitions ----------------


@pytest.mark.parametrize(
    "changes, msg",
    [
        ({"type": "flood"}, "type"),
        ({"type": 3}, "type"),
        ({"description": ""}, "description"),
        ({"description": "   "}, "description"),
        ({"description": "x" * 1001}, "description"),
        ({"lat": 90.0001}, "lat"),
        ({"lat": -90.5}, "lat"),
        ({"lon": 180.01}, "lon"),
        ({"lon": -181}, "lon"),
        ({"lat": math.nan}, "lat"),
        ({"lat": True}, "lat"),
        ({"injured": -1}, "injured"),
        ({"injured": True}, "injured"),
        ({"injured": 2.0}, "injured"),
        ({"floors": 0}, "floors"),
        ({"floors": -3}, "floors"),
        ({"building": "castle"}, "building"),
        ({"condition": "sprain"}, "condition"),
        ({"severity": "extreme"}, "severity"),
        ({"armed": 1}, "armed"),
        ({"location_name": ""}, "location_name"),
    ],
)
def test_rep_invariant_violations_raise_value_error(
    changes: dict[str, Any], msg: str
) -> None:
    with pytest.raises(ValueError, match=msg):
        make(**changes)


def test_incident_is_immutable() -> None:
    inc = make()
    with pytest.raises(dataclasses.FrozenInstanceError):
        inc.injured = 5  # type: ignore[misc]


# ---------------- as_facts: the interpreter's input ----------------


def test_as_facts_fields_are_a_subset_of_the_engine_schema() -> None:
    inc = make(
        injured=2,
        floors=14,
        building="commercial",
        condition="burns",
        severity="high",
        armed=True,
        hazmat=True,
        trapped=True,
    )
    facts = inc.as_facts()
    assert set(facts) <= set(INCIDENT_SCHEMA)
    for name, value in facts.items():
        expected = INCIDENT_SCHEMA[name]
        assert isinstance(value, expected), (name, value)


def test_every_schema_field_is_representable() -> None:
    names = {f.name for f in dataclasses.fields(Incident)}
    assert set(INCIDENT_SCHEMA) <= names


def test_as_facts_omits_unreported_fields_and_location_name() -> None:
    facts = make().as_facts()
    assert "floors" not in facts and "building" not in facts
    assert "location_name" not in facts
    assert facts["type"] == "fire" and facts["injured"] == 0
    assert facts["armed"] is False


# ---------------- from_mapping: untyped input (agent overrides, API) ----------------


def test_from_mapping_builds_an_equal_incident() -> None:
    assert Incident.from_mapping({**BASE, "floors": 3}) == make(floors=3)


@pytest.mark.parametrize(
    "data, msg",
    [
        ({**BASE, "colour": "red"}, "unknown field"),
        ({k: v for k, v in BASE.items() if k != "lat"}, "missing required field"),
        ({**BASE, "floors": "3"}, "floors"),
        ({**BASE, "description": 7}, "description"),
        ({**BASE, "lat": "33.7"}, "lat"),
        ({**BASE, "hazmat": "yes"}, "hazmat"),
    ],
)
def test_from_mapping_rejects_bad_input(data: dict[str, Any], msg: str) -> None:
    with pytest.raises(ValueError, match=msg):
        Incident.from_mapping(data)


# ---------------- summary ----------------


def test_summary_matches_spec_example_format() -> None:
    inc = make(floors=14, injured=2, trapped=True, lat=33.71, lon=73.055)
    assert inc.summary() == (
        "type=fire floors=14 injured=2 trapped=true location=Blue Area (33.7100, 73.0550)"
    )


def test_summary_shows_enums_and_flags_in_fixed_order() -> None:
    inc = make(
        type="crime", building="commercial", severity="high", armed=True, injured=1
    )
    assert inc.summary() == (
        "type=crime building=commercial injured=1 severity=high armed=true "
        "location=Blue Area (33.7100, 73.0550)"
    )
