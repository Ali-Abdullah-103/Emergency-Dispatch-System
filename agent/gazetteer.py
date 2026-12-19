"""Gazetteer: Islamabad / Rawalpindi place names -> coordinates.

Coordinates are ILLUSTRATIVE (approximate centres, good enough for haversine
distances in a course project), except the eight station locations, which are
taken from dsl.db.STATIONS so that distances reported by the agent agree with
the executor (spec §1.1).

Two kinds of place:
  * sectors, written letter-number, e.g. ``G-9``; a sub-sector such as ``G-9/2``
    (sub 1..4) resolves to its sector's coordinates under its own name;
  * named places (areas and landmarks), with aliases, e.g. ``Saddar`` ->
    ``Saddar RWP``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from dsl.db import STATIONS


@dataclass(frozen=True)
class Place:
    """A resolved location.

    AF: the point (lat, lon) known as `name`.
    RI: name non-empty; -90 <= lat <= 90; -180 <= lon <= 180.
    """

    name: str
    lat: float
    lon: float


# Sector -> (lat, lon). Station sectors come from the database seed.
_SECTORS: dict[str, tuple[float, float]] = {
    "F-6": STATIONS["F-6"],
    "G-9": STATIONS["G-9"],
    "E-11": STATIONS["E-11"],
    "I-8": STATIONS["I-8"],
    "E-7": (33.7300, 73.0500),
    "F-7": (33.7200, 73.0530),
    "F-8": (33.7090, 73.0370),
    "F-10": (33.6950, 73.0130),
    "F-11": (33.6840, 72.9880),
    "G-6": (33.7080, 73.0850),
    "G-7": (33.7010, 73.0700),
    "G-8": (33.6950, 73.0500),
    "G-10": (33.6780, 73.0150),
    "G-11": (33.6680, 72.9980),
    "G-13": (33.6500, 72.9700),
    "H-8": (33.6800, 73.0650),
    "H-9": (33.6700, 73.0500),
    "I-9": (33.6550, 73.0550),
    "I-10": (33.6450, 73.0350),
    "D-12": (33.7050, 72.9500),
}

# Named place (canonical) -> (lat, lon). Station areas come from the database seed.
_NAMED: dict[str, tuple[float, float]] = {
    "Blue Area": STATIONS["Blue Area"],
    "Chak Shahzad": STATIONS["Chak Shahzad"],
    "Saddar RWP": STATIONS["Saddar RWP"],
    "Bahria Town": STATIONS["Bahria Town"],
    "Centaurus": (33.7077, 73.0498),
    "Faisal Mosque": (33.7295, 73.0372),
    "Zero Point": (33.6935, 73.0650),
    "Aabpara": (33.7060, 73.0890),
    "PIMS": (33.7030, 73.0490),
    "Raja Bazaar": (33.6170, 73.0600),
    "Committee Chowk": (33.6140, 73.0630),
    "Faizabad": (33.6620, 73.0850),
    "Rawal Lake": (33.7000, 73.1300),
}

# Alias -> canonical named place.
_ALIASES: dict[str, str] = {
    "Saddar": "Saddar RWP",
    "Centaurus Mall": "Centaurus",
    "The Centaurus": "Centaurus",
    "Faisal Masjid": "Faisal Mosque",
    "Aabpara Market": "Aabpara",
    "PIMS Hospital": "PIMS",
}

_SECTOR_TEXT = re.compile(r"^([A-Z])\s?-?\s?(\d{1,2})(?:/(\d))?$", re.IGNORECASE)


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def lookup_sector(letter: str, number: int, sub: int | None = None) -> Place | None:
    """Resolve a sector or sub-sector.

    Parameters
    ----------
    letter : str
        Sector letter, either case.
    number : int
        Sector number.
    sub : int or None
        Sub-sector 1..4; any other value is ignored (whole sector).

    Returns
    -------
    Place or None
        ``Place("G-9/2", ...)`` with the sector's coordinates, or None if the
        sector is not in the gazetteer.
    """
    name = f"{letter.upper()}-{number}"
    if name not in _SECTORS:
        return None
    lat, lon = _SECTORS[name]
    if sub is not None and 1 <= sub <= 4:
        name = f"{name}/{sub}"
    return Place(name, lat, lon)


def lookup_name(text: str) -> Place | None:
    """Resolve operator-typed place text: a sector, sub-sector, name or alias.

    Parameters
    ----------
    text : str
        e.g. ``"g-9/2"``, ``"blue  area"``, ``"Saddar"``. Case and repeated
        whitespace are ignored.

    Returns
    -------
    Place or None
        The canonical place, or None if unknown or empty.
    """
    stripped = text.strip()
    m = _SECTOR_TEXT.match(stripped)
    if m:
        return lookup_sector(m[1], int(m[2]), int(m[3]) if m[3] else None)
    return named_places().get(_canonical_key(stripped))


def _canonical_key(text: str) -> str:
    key = _norm(text)
    for name in named_places():
        if _norm(name) == key:
            return name
    return text


def named_places() -> dict[str, Place]:
    """All named places and aliases (not sectors), mapped to canonical Places.

    Returns
    -------
    dict[str, Place]
        Surface name -> Place; aliases map to their canonical place. A new
        dict each call, so callers cannot alter the gazetteer.
    """
    places = {name: Place(name, lat, lon) for name, (lat, lon) in _NAMED.items()}
    for alias, canonical in _ALIASES.items():
        places[alias] = places[canonical]
    return places


def all_places() -> list[Place]:
    """Every distinct place in the gazetteer (sectors and named places)."""
    sectors = [Place(n, lat, lon) for n, (lat, lon) in _SECTORS.items()]
    named = [Place(n, lat, lon) for n, (lat, lon) in _NAMED.items()]
    return sectors + named
