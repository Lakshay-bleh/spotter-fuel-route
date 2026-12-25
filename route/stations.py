# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
"""Loads the fuel-price file once, geocodes each truck stop, and indexes the
stations on a coarse geographic grid so that "which stations lie near this
route" is answered in-memory without scanning all 8k rows per request."""
from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from django.conf import settings

from .geo import US_STATES, geocode_city, haversine_miles

GRID = 0.5  # cell size in degrees (~35 mi); stations are bucketed into cells.


@dataclass(frozen=True)
class Station:
    opis_id: str
    name: str
    address: str
    city: str
    state: str
    price: float
    lat: float
    lng: float

    @property
    def label(self) -> str:
        return f"{self.name}, {self.city}, {self.state}"


def _cell(lat: float, lng: float) -> tuple[int, int]:
    return (int(lat // GRID), int(lng // GRID))


@lru_cache(maxsize=1)
def load_stations() -> list[Station]:
    """Read + geocode the CSV once. Duplicate truck stops (same OPIS id appears
    more than once in the source) are collapsed to their cheapest price."""
    best: dict[str, Station] = {}
    with open(settings.FUEL_CSV, newline="") as fh:
        for row in csv.DictReader(fh):
            state = row["State"].strip().upper()
            if state not in US_STATES:
                continue
            try:
                price = float(row["Retail Price"])
            except (KeyError, ValueError):
                continue
            coord = geocode_city(row["City"], state)
            if coord is None:
                continue
            key = row["OPIS Truckstop ID"] or f"{row['City']}|{state}|{price}"
            prev = best.get(key)
            if prev is None or price < prev.price:
                best[key] = Station(
                    opis_id=row["OPIS Truckstop ID"],
                    name=row["Truckstop Name"].strip(),
                    address=row["Address"].strip(),
                    city=row["City"].strip(),
                    state=state,
                    price=round(price, 4),
                    lat=coord[0],
                    lng=coord[1],
                )
    return list(best.values())


@lru_cache(maxsize=1)
def station_grid() -> dict[tuple[int, int], list[Station]]:
    grid: dict[tuple[int, int], list[Station]] = defaultdict(list)
    for s in load_stations():
        grid[_cell(s.lat, s.lng)].append(s)
    return grid


def stations_near_point(lat: float, lng: float, radius_miles: float) -> list[Station]:
    """Stations within radius_miles of a point, using the 3x3 neighbourhood of
    grid cells so we never scan the full list."""
    grid = station_grid()
    out: list[Station] = []
    c = _cell(lat, lng)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            for s in grid.get((c[0] + dr, c[1] + dc), ()):
                if haversine_miles((lat, lng), (s.lat, s.lng)) <= radius_miles:
                    out.append(s)
    return out
