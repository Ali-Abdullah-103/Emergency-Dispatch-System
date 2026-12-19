"""Extractors: operator text -> structured incident fields (spec §6.2).

`RuleBasedExtractor` is the default, deterministic extractor. Every pattern it
uses lives in the module-level tables below (PATTERNS, TYPE_PATTERNS, ...), so
the whole "grammar" of an emergency report can be reviewed in one place. All
patterns are case-insensitive.

Decisions beyond the spec's starting pattern set (recorded in PROGRESS.md):
  * an injury count needs an injury word: "2 people injured", "3 casualties",
    "12 workers hurt" count; "5 people trapped" does not;
  * several counts -> the largest (a report often repeats the same people);
  * a weapon word alone makes the incident a crime ("man waving a pistol");
  * several building words -> the first in the text; severity high beats low;
  * several places -> the earliest in the text, ties -> the longest match.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol

from agent.gazetteer import Place, lookup_sector, named_places
from agent.incident import MAX_DESCRIPTION, field_error

# ---------------------------------------------------------------------------
# Pattern tables
# ---------------------------------------------------------------------------

_F = re.IGNORECASE

NUMBER_WORDS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}  # fmt: skip
ORDINAL_WORDS: dict[str, int] = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}  # fmt: skip
_NUM = r"(\d{1,3}|" + "|".join(NUMBER_WORDS) + r")"
_ORD = "|".join(ORDINAL_WORDS)

CHEMICAL = re.compile(r"\b(gas|chemical|toxic|fuel).{0,15}(leak|spill)", _F)

# Candidate incident types. Resolution order is TYPE_PRIORITY.
TYPE_PATTERNS: dict[str, re.Pattern[str]] = {
    "chemical": CHEMICAL,
    "fire": re.compile(r"\b(fire|blaze|burning|smoke|flames?)\b", _F),
    "accident": re.compile(
        r"\b(accidents?|crash(?:ed|es)?|collisions?|collided|hit by|overturned)\b", _F
    ),
    "medical": re.compile(
        r"\b(collapsed|unconscious|not breathing|heart attack|cardiac arrest"
        r"|chest pain|seizure|fainted|stroke|choking)\b",
        _F,
    ),
    "crime": re.compile(
        r"\b(robbery|theft|assault|shooting|stabbing|break-?in|mugging)\b", _F
    ),
}

# chemical > fire > crime (if armed) > accident > medical > crime > other
TYPE_PRIORITY: tuple[str, ...] = (
    "chemical",
    "fire",
    "armed_crime",
    "accident",
    "medical",
    "crime",
)

FLAG_PATTERNS: dict[str, re.Pattern[str]] = {
    "armed": re.compile(
        r"\b(guns?|gunfire|gunshots?|pistols?|rifles?|knife|knives|armed|weapons?"
        r"|firing|shooting|shot|stabbing|stabbed)\b",
        _F,
    ),
    "trapped": re.compile(r"\b(trapped|stuck|pinned)\b", _F),
    "hazmat": CHEMICAL,
}

# Field -> ordered (value, pattern): for condition the first listed value that
# matches wins; for building the earliest match in the text wins.
CONDITION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "cardiac",
        re.compile(r"\b(heart attack|cardiac|not breathing|no pulse|chest pain)\b", _F),
    ),
    (
        "breathing",
        re.compile(
            r"\b(choking|difficulty breathing|can'?t breathe|short(ness)? of breath"
            r"|asthma)\b",
            _F,
        ),
    ),
    ("burns", re.compile(r"\b(burns|burned|burnt)\b", _F)),
    (
        "trauma",
        re.compile(r"\b(bleeding|fractured?|broken (arm|leg)|head injury)\b", _F),
    ),
)
BUILDING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("residential", re.compile(r"\b(house|home|apartment|flat)\b", _F)),
    ("commercial", re.compile(r"\b(plaza|mall|office|market|shop|store|bank)\b", _F)),
    ("industrial", re.compile(r"\b(factory|warehouse|plant)\b", _F)),
)
# Severity: the highest level mentioned wins.
SEVERITY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("high", re.compile(r"\b(serious|critical|severe|major)\b", _F)),
    ("medium", re.compile(r"\b(moderate)\b", _F)),
    ("low", re.compile(r"\b(minor|small|slight)\b", _F)),
)

INJURY_WORD = r"(injured|injuries|hurt|wounded|casualties|victims)"
INJURED_COUNT = re.compile(
    r"(?<!\bno[\s-])\b" + _NUM + r"\s+(?:[a-z]+\s+){0,2}?" + INJURY_WORD + r"\b", _F
)
INJURED_ONE = re.compile(
    r"\b(someone|somebody|a (?:man|woman|person|child|boy|girl))\s+"
    r"(?:is\s+|was\s+|got\s+)?(injured|hurt|wounded|bleeding)\b",
    _F,
)
INJURED_NONE = re.compile(
    r"\b(no[- ]?one|nobody)\s+(?:is\s+|was\s+)?(injured|hurt)\b"
    r"|\bno\s+(injuries|casualties)\b",
    _F,
)

FLOORS = (
    re.compile(r"\b(\d{1,3})(?:st|nd|rd|th)?[\s-]+(?:floors?|stor(?:e?y|ies))\b", _F),
    re.compile(r"\bfloor\s+(\d{1,3})\b", _F),
    re.compile(r"\b(" + _ORD + r")\s+floor\b", _F),
)

SECTOR = re.compile(r"\b([DEFGHI])\s?-?\s?(\d{1,2})(?:/(\d))?\b", _F)


def _named_place_pattern() -> re.Pattern[str]:
    names = sorted(named_places(), key=len, reverse=True)  # longest first
    alternatives = (r"\s+".join(map(re.escape, n.split())) for n in names)
    return re.compile(r"\b(" + "|".join(alternatives) + r")\b", _F)


NAMED_PLACE = _named_place_pattern()

# ---------------------------------------------------------------------------
# ADTs
# ---------------------------------------------------------------------------

REQUIRED = ("type", "location")
LOCATION_FIELDS = ("lat", "lon", "location_name")


def evidence_key(name: str) -> str:
    """Evidence field for an extracted field: lat/lon/location_name -> "location"."""
    return "location" if name in LOCATION_FIELDS else name


@dataclass(frozen=True)
class Evidence:
    """A span of the input that supports one extracted value.

    AF: input[start:end] == text says that `field` has value `value`.
    RI: 0 <= start < end; len(text) == end - start.
    """

    field: str
    value: object
    start: int
    end: int
    text: str

    def __post_init__(self) -> None:
        if not (0 <= self.start < self.end and len(self.text) == self.end - self.start):
            raise ValueError(f"bad evidence span {self!r}")


@dataclass(frozen=True)
class ExtractionResult:
    """What one piece of operator text says.

    AF: the incident facts `fields` stated in the text, the required facts
        `missing` it does not state, the spans `evidence` that state them, and
        which extractor produced them (`source`).
    RI: every value in fields is valid for Incident (field_error is None);
        lat, lon, location_name are all present or all absent;
        missing ⊆ REQUIRED, and a required fact is in missing iff it is not in
        fields (no fact is both);
        every field has at least one Evidence whose evidence_key matches;
        source in {"rules", "llm", "llm->rules-fallback"}.
    Safety from rep exposure: fields is copied into a read-only mapping;
        the other attributes are tuples of immutable values.
    """

    fields: Mapping[str, object]
    missing: tuple[str, ...]
    evidence: tuple[Evidence, ...]
    source: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))
        self._check_rep()

    def _check_rep(self) -> None:
        for name, value in self.fields.items():
            error = field_error(name, value)
            if error:
                raise ValueError(error)
        has_location = [n in self.fields for n in LOCATION_FIELDS]
        if any(has_location) and not all(has_location):
            raise ValueError("lat, lon and location_name must come together")
        present = {"type": "type" in self.fields, "location": all(has_location)}
        for req in REQUIRED:
            if present[req] == (req in self.missing):
                raise ValueError(
                    f"{req!r} must be in exactly one of fields and missing "
                    "(found in both or neither)"
                )
        if not set(self.missing) <= set(REQUIRED):
            raise ValueError(f"missing may only list {REQUIRED}")
        covered = {e.field for e in self.evidence}
        for name in self.fields:
            if evidence_key(name) not in covered:
                raise ValueError(f"no evidence for field {name!r}")
        if self.source not in ("rules", "llm", "llm->rules-fallback"):
            raise ValueError(f"unknown source {self.source!r}")


class Extractor(Protocol):
    """Anything that turns operator text into an ExtractionResult."""

    def extract(self, text: str) -> ExtractionResult:
        """Extract incident fields from `text`.

        Pre: text is not blank and has at most 1000 characters (else ValueError).
        Post: see ExtractionResult's rep invariant.
        """
        ...


# ---------------------------------------------------------------------------
# Rule-based extractor
# ---------------------------------------------------------------------------


def _number(token: str) -> int:
    t = token.lower()
    return NUMBER_WORDS[t] if t in NUMBER_WORDS else int(t)


@dataclass
class _Builder:
    """Mutable scratch state for one extract() call (never escapes it)."""

    text: str
    fields: dict[str, object] = field(default_factory=dict)
    evidence: list[Evidence] = field(default_factory=list)

    def add(self, name: str, value: object, m: re.Match[str], group: int = 0) -> None:
        self.fields[name] = value
        self.cite(name, value, m, group)

    def cite(self, name: str, value: object, m: re.Match[str], group: int = 0) -> None:
        start, end = m.span(group)
        self.evidence.append(Evidence(name, value, start, end, self.text[start:end]))


class RuleBasedExtractor:
    """Deterministic, regex-table extractor (the default; spec §6.2)."""

    def extract(self, text: str) -> ExtractionResult:
        """Extract incident fields from operator text.

        Parameters
        ----------
        text : str
            What the operator typed.

        Returns
        -------
        ExtractionResult
            source == "rules"; evidence sorted by position.

        Raises
        ------
        ValueError
            If the precondition is violated.

        Notes
        -----
        Pre: text is not blank and len(text) <= 1000.
        Post: every value in fields is valid for Incident; missing lists the
        required facts (type, location) not found; each extracted field has at
        least one Evidence span with text == input[start:end].
        """
        if not text.strip() or len(text) > MAX_DESCRIPTION:
            raise ValueError(
                f"text must be non-blank and at most {MAX_DESCRIPTION} characters"
            )
        b = _Builder(text)
        steps: tuple[Callable[[_Builder], None], ...] = (
            _extract_flags,
            _extract_type,
            _extract_condition,
            _extract_building,
            _extract_severity,
            _extract_injured,
            _extract_floors,
            _extract_location,
        )
        for step in steps:
            step(b)
        missing = tuple(
            r
            for r, ok in (("type", "type" in b.fields), ("location", "lat" in b.fields))
            if not ok
        )
        evidence = tuple(sorted(b.evidence, key=lambda e: (e.start, e.end, e.field)))
        return ExtractionResult(b.fields, missing, evidence, "rules")


def _extract_flags(b: _Builder) -> None:
    for name, pattern in FLAG_PATTERNS.items():
        for m in pattern.finditer(b.text):
            b.add(name, True, m)


def _extract_type(b: _Builder) -> None:
    found = {t: list(p.finditer(b.text)) for t, p in TYPE_PATTERNS.items()}
    if b.fields.get("armed"):
        # a weapon makes it a crime; cite the crime words, else the weapon words
        found["armed_crime"] = found["crime"] or list(
            FLAG_PATTERNS["armed"].finditer(b.text)
        )
    for candidate in TYPE_PRIORITY:
        matches = found.get(candidate)
        if matches:
            value = "crime" if candidate == "armed_crime" else candidate
            for m in matches:
                b.add("type", value, m)
            return


def _extract_condition(b: _Builder) -> None:
    for value, pattern in CONDITION_PATTERNS:
        matches = list(pattern.finditer(b.text))
        if matches:
            for m in matches:
                b.add("condition", value, m)
            return


def _extract_building(b: _Builder) -> None:
    hits = [(m, v) for v, p in BUILDING_PATTERNS for m in p.finditer(b.text)]
    if hits:
        m, value = min(hits, key=lambda h: h[0].start())
        b.add("building", value, m)


def _extract_severity(b: _Builder) -> None:
    for value, pattern in SEVERITY_PATTERNS:
        matches = list(pattern.finditer(b.text))
        if matches:
            for m in matches:
                b.add("severity", value, m)
            return


def _injury_counts(text: str) -> Iterator[tuple[int, re.Match[str]]]:
    for m in INJURED_NONE.finditer(text):
        yield 0, m
    for m in INJURED_ONE.finditer(text):
        yield 1, m
    for m in INJURED_COUNT.finditer(text):
        yield _number(m[1]), m


def _extract_injured(b: _Builder) -> None:
    counts = list(_injury_counts(b.text))
    if counts:
        best = max(n for n, _ in counts)
        b.fields["injured"] = best
        for n, m in counts:
            if n == best:
                b.cite("injured", n, m)


def _extract_floors(b: _Builder) -> None:
    for pattern in FLOORS:
        for m in pattern.finditer(b.text):
            token = m[1].lower()
            n = ORDINAL_WORDS[token] if token in ORDINAL_WORDS else int(token)
            if n >= 1:
                b.add("floors", n, m)
                return


def _location_candidates(text: str) -> Iterator[tuple[re.Match[str], Place]]:
    for m in SECTOR.finditer(text):
        place = lookup_sector(m[1], int(m[2]), int(m[3]) if m[3] else None)
        if place is not None:
            yield m, place
    places = named_places()
    by_key = {" ".join(n.split()).casefold(): p for n, p in places.items()}
    for m in NAMED_PLACE.finditer(text):
        yield m, by_key[" ".join(m[0].split()).casefold()]


def _extract_location(b: _Builder) -> None:
    candidates = list(_location_candidates(b.text))
    if not candidates:
        return
    m, place = min(candidates, key=lambda c: (c[0].start(), -c[0].end()))
    b.fields.update(lat=place.lat, lon=place.lon, location_name=place.name)
    b.cite("location", place.name, m)
