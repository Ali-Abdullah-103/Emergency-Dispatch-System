"""The Incident ADT: one reported emergency, as the rule engine sees it.

Abstraction function
    AF(type, description, lat, lon, location_name, injured, floors, building,
       condition, severity, armed, hazmat, trapped)
      = an emergency of kind `type` at the point (lat, lon), known to the operator
        as `location_name`, reported in the words `description`, with `injured`
        people hurt; each optional field (floors, building, condition, severity)
        is the stated fact, or "not reported" when None; the flags say whether
        weapons, hazardous material or trapped people were reported.

Rep invariant
    type in TYPES; description is a str, not blank, at most 1000 characters;
    lat, lon are finite real numbers (not bool) with -90 <= lat <= 90 and
    -180 <= lon <= 180; location_name is a non-blank str; injured is an int (not
    bool) >= 0; floors is None or an int (not bool) >= 1; building, condition,
    severity are None or in BUILDINGS, CONDITIONS, SEVERITIES; armed, hazmat,
    trapped are bool.

Safety from rep exposure
    The class is a frozen dataclass whose fields are all immutable values, so
    clients cannot change an Incident after the rep invariant has been checked.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

TYPES: tuple[str, ...] = ("fire", "medical", "accident", "crime", "chemical", "other")
BUILDINGS: tuple[str, ...] = ("residential", "commercial", "industrial")
CONDITIONS: tuple[str, ...] = ("cardiac", "trauma", "breathing", "burns", "other")
SEVERITIES: tuple[str, ...] = ("low", "medium", "high")
MAX_DESCRIPTION = 1000

REQUIRED: tuple[str, ...] = ("type", "description", "lat", "lon", "location_name")

# Order in which reported facts are shown by summary() (spec §1.1).
SUMMARY_ORDER: tuple[str, ...] = (
    "type",
    "building",
    "floors",
    "injured",
    "condition",
    "severity",
    "armed",
    "hazmat",
    "trapped",
)

_ENUMS: dict[str, tuple[str, ...]] = {
    "type": TYPES,
    "building": BUILDINGS,
    "condition": CONDITIONS,
    "severity": SEVERITIES,
}


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_real(v: object) -> bool:
    return (
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
    )


def field_error(name: str, value: object) -> str | None:
    """Check one Incident field value against the rep invariant.

    Parameters
    ----------
    name : str
        An Incident field name.
    value : object
        Candidate value for that field.

    Returns
    -------
    str or None
        None if `value` is allowed for `name`, otherwise a message naming the field.

    Raises
    ------
    ValueError
        If `name` is not an Incident field.

    Notes
    -----
    Pre: none. Post: returns None iff an Incident with this value for `name`
    (and valid other fields) satisfies the rep invariant. Shared by Incident,
    ExtractionResult and the API so the rule exists in one place.
    """
    if name in _ENUMS:
        allowed = _ENUMS[name]
        if name != "type" and value is None:
            return None
        if not isinstance(value, str) or value not in allowed:
            return f"{name} must be one of {', '.join(allowed)}, got {value!r}"
        return None
    if name == "description":
        if not isinstance(value, str) or not value.strip():
            return "description must be a non-empty string"
        if len(value) > MAX_DESCRIPTION:
            return f"description longer than {MAX_DESCRIPTION} characters"
        return None
    if name == "location_name":
        if not isinstance(value, str) or not value.strip():
            return "location_name must be a non-empty string"
        return None
    if name in ("lat", "lon"):
        limit = 90.0 if name == "lat" else 180.0
        if not _is_real(value):
            return f"{name} must be a finite number, got {value!r}"
        assert isinstance(value, (int, float))
        if not -limit <= value <= limit:
            return f"{name} must be in [-{limit:g}, {limit:g}], got {value}"
        return None
    if name == "injured":
        if not _is_int(value):
            return f"injured must be an int, got {value!r}"
        assert isinstance(value, int)
        return None if value >= 0 else f"injured must be >= 0, got {value}"
    if name == "floors":
        if value is None:
            return None
        if not _is_int(value):
            return f"floors must be an int or None, got {value!r}"
        assert isinstance(value, int)
        return None if value >= 1 else f"floors must be >= 1, got {value}"
    if name in ("armed", "hazmat", "trapped"):
        return None if isinstance(value, bool) else f"{name} must be a bool"
    raise ValueError(f"unknown field {name!r}")


@dataclass(frozen=True)
class Incident:
    """One reported emergency (see module docstring for AF and RI)."""

    type: str
    description: str
    lat: float
    lon: float
    location_name: str
    injured: int = 0
    floors: int | None = None
    building: str | None = None
    condition: str | None = None
    severity: str | None = None
    armed: bool = False
    hazmat: bool = False
    trapped: bool = False

    def __post_init__(self) -> None:
        self._check_rep()

    def _check_rep(self) -> None:
        """Raise ValueError if the rep invariant does not hold."""
        for f in dataclasses.fields(self):
            error = field_error(f.name, getattr(self, f.name))
            if error:
                raise ValueError(error)

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> Incident:
        """Build an Incident from untyped data (operator overrides, JSON).

        Parameters
        ----------
        data : Mapping[str, object]
            Field name -> value. Must contain every field in REQUIRED.

        Returns
        -------
        Incident
            An Incident with exactly these values (others defaulted).

        Raises
        ------
        ValueError
            If a key is not an Incident field, a required field is missing, or
            a value violates the rep invariant.

        Notes
        -----
        Pre: none. Post: result satisfies the rep invariant and
        getattr(result, k) == data[k] for every key k.
        """
        names = {f.name for f in dataclasses.fields(cls)}
        unknown = sorted(set(data) - names)
        if unknown:
            raise ValueError(f"unknown field(s): {', '.join(unknown)}")
        absent = [k for k in REQUIRED if k not in data]
        if absent:
            raise ValueError(f"missing required field(s): {', '.join(absent)}")
        for name, value in data.items():
            error = field_error(name, value)
            if error:
                raise ValueError(error)
        kwargs: dict[str, Any] = dict(data)
        return cls(**kwargs)

    def as_facts(self) -> dict[str, object]:
        """Return the facts the EDL interpreter evaluates rules against.

        Returns
        -------
        dict[str, object]
            Field name -> value for every field except `location_name`,
            omitting fields that were not reported (None).

        Notes
        -----
        Pre: none. Post: keys are a subset of dsl.validator.INCIDENT_SCHEMA and
        each value has the type the schema expects. A missing key and a None
        value mean the same to the interpreter ("never matches").
        """
        return {
            f.name: getattr(self, f.name)
            for f in dataclasses.fields(self)
            if f.name != "location_name" and getattr(self, f.name) is not None
        }

    def summary(self) -> str:
        """One-line description in the spec §1.1 format.

        Returns
        -------
        str
            e.g. ``type=fire floors=14 injured=2 trapped=true location=Blue Area
            (33.7100, 73.0550)``: reported facts in SUMMARY_ORDER, then the place.
        """
        facts = format_facts({k: getattr(self, k) for k in SUMMARY_ORDER})
        return f"{facts} location={self.location_name} ({self.lat:.4f}, {self.lon:.4f})"


def format_facts(fields: Mapping[str, object]) -> str:
    """Format reported facts as ``name=value`` pairs in SUMMARY_ORDER.

    Parameters
    ----------
    fields : Mapping[str, object]
        Any subset of Incident fields (e.g. a partial extraction).

    Returns
    -------
    str
        Space-separated pairs for the facts in SUMMARY_ORDER that are reported:
        not None, not False, and for `injured` not 0. Booleans print as ``true``.
    """
    parts = []
    for name in SUMMARY_ORDER:
        value = fields.get(name)
        if value is None or value is False or (name == "injured" and value == 0):
            continue
        shown = "true" if value is True else str(value)
        parts.append(f"{name}={shown}")
    return " ".join(parts)
