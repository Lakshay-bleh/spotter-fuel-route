# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
"""Offline geocoding and geometry helpers.

Fuel-station cities are geocoded against the US Census Gazetteer (shipped with
the project) so that NO external geocoding call is needed. The only outbound
network call in the whole service is the single routing request in osrm.py.
"""
from __future__ import annotations

import csv
import math
import re
from functools import lru_cache

from django.conf import settings

EARTH_RADIUS_MILES = 3958.7613

# US states + DC. Stations outside these (e.g. Canadian provinces in the source
# file) are ignored, because the brief says both endpoints are within the USA.
US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL",
    "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT",
    "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
}

_SUFFIX = re.compile(
    r"\b(city|town|village|borough|cdp|municipality|township|twp|"
    r"comunidad|zona urbana|urbana|balance|government)\b",
    re.IGNORECASE,
)


def normalize_place(name: str) -> str:
    """Strip Census LSAD suffixes and punctuation so 'Big Cabin town' matches
    'Big Cabin', and expand the Saint/St abbreviation both ways."""
    n = _SUFFIX.sub("", name)
    n = re.sub(r"[^a-z0-9 ]", "", n.lower())
    n = re.sub(r"\bst\b", "saint", n)
    return re.sub(r"\s+", " ", n).strip()


@lru_cache(maxsize=1)
def place_index() -> dict[tuple[str, str], tuple[float, float]]:
    """(STATE, normalized-city) -> (lat, lng). Built once, then cached."""
    index: dict[tuple[str, str], tuple[float, float]] = {}
    for path in settings.GAZ_FILES:
        with open(path, encoding="latin-1") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                row = {k.strip(): v for k, v in row.items()}
                try:
                    coord = (float(row["INTPTLAT"]), float(row["INTPTLONG"]))
                except (KeyError, ValueError):
                    continue
                key = (row["USPS"], normalize_place(row["NAME"]))
                # First writer wins (places file is loaded before cousubs).
                index.setdefault(key, coord)
    return index


def geocode_city(city: str, state: str) -> tuple[float, float] | None:
    return place_index().get((state.strip().upper(), normalize_place(city)))


def haversine_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def parse_location(value: str) -> tuple[float, float] | None:
    """Accept either 'lat,lng' or 'City, ST'."""
    value = value.strip()
    m = re.fullmatch(r"\s*(-?\d+\.?\d*)\s*,\s*(-?\d+\.?\d*)\s*", value)
    if m:
        lat, lng = float(m.group(1)), float(m.group(2))
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            return (lat, lng)
    m = re.fullmatch(r"\s*(.+?)\s*,\s*([A-Za-z]{2})\s*", value)
    if m:
        return geocode_city(m.group(1), m.group(2))
    return None
