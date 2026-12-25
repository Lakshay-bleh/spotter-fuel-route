# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
"""The one and only outbound call to the free routing API (OSRM public demo
server). We ask for the full route geometry once and do everything else -- fuel
stops, costs, distances -- locally from that single response."""
from __future__ import annotations

import requests
from django.conf import settings

TIMEOUT = 20


class RoutingError(RuntimeError):
    pass


def fetch_route(start: tuple[float, float], finish: tuple[float, float]) -> dict:
    """Return {'distance_miles', 'duration_hours', 'geometry': [[lng,lat], ...]}.

    Exactly one HTTP request is made (the brief asks for one, two or three; we
    use one). OSRM wants lng,lat order.
    """
    coords = f"{start[1]},{start[0]};{finish[1]},{finish[0]}"
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords}"
    params = {"overview": "full", "geometries": "geojson", "alternatives": "false", "steps": "false"}
    try:
        resp = requests.get(url, params=params, timeout=TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        raise RoutingError(f"routing provider unreachable: {exc}") from exc
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(f"no route found: {data.get('code', 'unknown')}")
    route = data["routes"][0]
    return {
        "distance_miles": route["distance"] / 1609.344,
        "duration_hours": route["duration"] / 3600.0,
        "geometry": route["geometry"]["coordinates"],  # [[lng, lat], ...]
    }
