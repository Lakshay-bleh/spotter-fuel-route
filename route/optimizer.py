# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
"""Turns a route geometry + the fuel stations near it into the cheapest set of
fuel stops.

Model (stated explicitly because the brief leaves it open):
  * "Total money spent on fuel" is the cost of every gallon the trip burns
    (distance / 10 mpg), so by default the tank starts EMPTY and all fuel is
    paid for. (start_full=true instead begins with a free full tank and only
    charges for refuels en route.)
  * Tank capacity is VEHICLE_RANGE_MILES of range (500 mi -> 50 gal at 10 mpg),
    so no leg between consecutive stops -- or origin->first, last->destination
    -- may exceed the range.
  * A station is usable only if it lies within ROUTE_CORRIDOR_MILES of the
    route; its position is the distance travelled along the route to reach it.

Optimality:
  We are always standing at a fuel node (the origin counts as one). The classic
  gas-station greedy is optimal: if a cheaper node is reachable within one tank,
  buy just enough to coast there; otherwise fill the tank and drive to the
  cheapest node within range, carrying the locally-cheapest fuel as far as it
  goes. With a fixed trip distance this minimises total cost.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from django.conf import settings

from .geo import haversine_miles
from .stations import Station, stations_near_point


@dataclass
class FuelStop:
    station: Station
    distance_along_route_miles: float
    price_per_gallon_usd: float
    gallons: float
    cost_usd: float


@dataclass
class RoutePlan:
    distance_miles: float
    duration_hours: float
    geometry: list[list[float]]
    stops: list[FuelStop] = field(default_factory=list)
    total_fuel_cost_usd: float = 0.0
    total_gallons: float = 0.0
    feasible: bool = True
    note: str = ""


@dataclass
class _Node:
    pos: float          # miles along the route
    price: float        # USD/gallon (math.inf means "do not buy here")
    station: Station | None


def _positioned_stations(geometry, corridor, sample_miles):
    """Walk the route once, accumulating distance, and attach to each nearby
    station the distance-along-route where the route passes closest to it.
    geometry is OSRM's [[lng, lat], ...]. Returns [(pos, Station)] sorted by pos,
    one entry per station (its nearest approach)."""
    best: dict[str, tuple[float, float, Station]] = {}
    travelled = 0.0
    last = None
    since_sample = sample_miles
    for lng, lat in geometry:
        point = (lat, lng)
        if last is not None:
            step = haversine_miles(last, point)
            travelled += step
            since_sample += step
        last = point
        if since_sample < sample_miles:
            continue
        since_sample = 0.0
        for s in stations_near_point(lat, lng, corridor):
            detour = haversine_miles(point, (s.lat, s.lng))
            prev = best.get(s.opis_id)
            if prev is None or detour < prev[0]:
                best[s.opis_id] = (detour, travelled, s)
    return sorted(((pos, st) for _, pos, st in best.values()), key=lambda ps: ps[0])


def plan_route(route: dict, *, start_full: bool = False) -> RoutePlan:
    rng = settings.VEHICLE_RANGE_MILES
    mpg = settings.VEHICLE_MPG
    corridor = settings.ROUTE_CORRIDOR_MILES
    distance = route["distance_miles"]

    plan = RoutePlan(
        distance_miles=round(distance, 2),
        duration_hours=round(route["duration_hours"], 2),
        geometry=route["geometry"],
    )

    stations = _positioned_stations(route["geometry"], corridor, sample_miles=max(2.0, corridor))

    # Build the node list the vehicle can refuel at: the origin, then every
    # usable station ahead of it, in order. The origin is a free full tank when
    # start_full, otherwise a pump priced at the cheapest station within range.
    usable = [(p, s) for p, s in stations if 0.0 < p <= distance + 1e-6]
    nodes: list[_Node] = []
    if start_full:
        nodes.append(_Node(0.0, math.inf, None))
        tank = rng
    else:
        reach0 = [s for p, s in usable if p <= rng + 1e-6]
        if not reach0 and distance > 1e-6:
            plan.feasible = False
            plan.note = f"No fuel station within {rng:.0f} mi of the start."
            return plan
        if reach0:
            origin_station = min(reach0, key=lambda s: s.price)
            nodes.append(_Node(0.0, origin_station.price, origin_station))
        else:  # trip shorter than one tank and no station near start
            nodes.append(_Node(0.0, math.inf, None))
        tank = 0.0
    nodes.extend(_Node(p, s.price, s) for p, s in usable)

    cost = 0.0
    gallons = 0.0
    stops: list[FuelStop] = []
    i = 0  # index of the node we are currently standing at
    pos = 0.0

    while pos < distance - 1e-6:
        if pos + tank >= distance - 1e-6:
            break  # can coast to the destination on what's in the tank

        node = nodes[i]
        # Nodes strictly ahead that a full tank from here could reach.
        ahead = [n for n in nodes[i + 1:] if n.pos <= pos + rng + 1e-6]
        reachable_end = (distance <= pos + rng + 1e-6)
        if not ahead and not reachable_end:
            plan.feasible = False
            plan.note = (
                f"No fuel station within {rng:.0f} mi after mile {pos:.0f}; "
                "route cannot be completed within range using the price file."
            )
            return plan

        cheaper_ahead = [n for n in ahead if n.price < node.price]
        if cheaper_ahead:
            target = min(cheaper_ahead, key=lambda n: n.pos)  # nearest cheaper
            need = (target.pos - pos) - tank
        else:
            # Nothing cheaper within range: fill up (bounded by what finishes the
            # trip) and move to the cheapest node within range, or the end.
            need = min(rng, distance - pos) - tank
            target = min(ahead, key=lambda n: n.price) if ahead else None

        if node.price != math.inf and need > 1e-9:
            g = need / mpg
            c = g * node.price
            tank += need
            cost += c
            gallons += g
            if node.station is not None:
                stops.append(FuelStop(
                    station=node.station,
                    distance_along_route_miles=round(pos, 1),
                    price_per_gallon_usd=node.station.price,
                    gallons=round(g, 2),
                    cost_usd=round(c, 2),
                ))

        if target is None:
            break
        tank -= (target.pos - pos)  # drive to the next node
        pos = target.pos
        i = nodes.index(target)

    plan.stops = stops
    plan.total_fuel_cost_usd = round(cost, 2)
    plan.total_gallons = round(gallons, 2)
    if plan.feasible and not plan.note:
        plan.note = f"{len(stops)} fuel stop(s); range {rng:.0f} mi at {mpg:.0f} mpg."
    return plan
