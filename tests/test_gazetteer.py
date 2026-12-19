"""Tests for the gazetteer (PROJECT_SPEC.md §6.2).

Partitions
----------
size / data   : ≥ 30 places · every station in dsl/db.py present with identical
                coordinates · every coordinate inside the Islamabad–Rawalpindi box
lookup_sector : sector · sector with sub-sector (1–4) · sub-sector out of range ·
                lower-case letter · unknown sector
lookup_name   : canonical name · alias · sector text ("g-9/2") · different case and
                spacing · unknown name · empty
named_places  : multi-word names, aliases included, no sectors
"""

import pytest

from agent.gazetteer import (
    Place,
    all_places,
    lookup_name,
    lookup_sector,
    named_places,
)
from dsl.db import STATIONS


def test_has_at_least_30_places() -> None:
    assert len(all_places()) >= 30


@pytest.mark.parametrize("station", sorted(STATIONS))
def test_every_station_resolves_to_its_database_coordinates(station: str) -> None:
    place = lookup_name(station)
    assert place is not None
    assert (place.lat, place.lon) == STATIONS[station]


def test_all_coordinates_lie_in_the_twin_cities() -> None:
    for p in all_places():
        assert 33.45 <= p.lat <= 33.80 and 72.85 <= p.lon <= 73.25, p


@pytest.mark.parametrize(
    "letter, number, sub, expected",
    [
        ("G", 9, None, "G-9"),
        ("g", 9, None, "G-9"),
        ("G", 9, 2, "G-9/2"),
        ("I", 9, 4, "I-9/4"),
        ("F", 6, 7, "F-6"),  # sub-sector 7 does not exist: whole sector
    ],
)
def test_lookup_sector(
    letter: str, number: int, sub: int | None, expected: str
) -> None:
    place = lookup_sector(letter, number, sub)
    assert place is not None and place.name == expected
    parent = lookup_sector(letter, number)
    assert parent is not None
    assert (place.lat, place.lon) == (parent.lat, parent.lon)


@pytest.mark.parametrize("letter, number", [("G", 99), ("Z", 9), ("E", 1)])
def test_lookup_unknown_sector_is_none(letter: str, number: int) -> None:
    assert lookup_sector(letter, number) is None


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Blue Area", "Blue Area"),
        ("blue   area", "Blue Area"),
        ("Saddar", "Saddar RWP"),
        ("Centaurus Mall", "Centaurus"),
        ("g-9/2", "G-9/2"),
        ("G 10", "G-10"),
        ("  F-7 ", "F-7"),
    ],
)
def test_lookup_name(text: str, expected: str) -> None:
    place = lookup_name(text)
    assert isinstance(place, Place) and place.name == expected


@pytest.mark.parametrize("text", ["Atlantis", "", "G-99"])
def test_lookup_unknown_name_is_none(text: str) -> None:
    assert lookup_name(text) is None


def test_named_places_include_aliases_but_not_sectors() -> None:
    names = named_places()
    assert "Blue Area" in names and "Centaurus Mall" in names
    assert names["Centaurus Mall"].name == "Centaurus"
    assert not any(n[0] in "DEFGHI" and n[1:2] == "-" for n in names)
