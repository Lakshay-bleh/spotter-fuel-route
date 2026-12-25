# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
"""HTTP layer: one endpoint that takes a start and finish, makes a single
routing call, plans the cheapest fuel stops and returns everything the client
needs to draw the map."""
from __future__ import annotations

from django.shortcuts import render
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .geo import parse_location
from .optimizer import plan_route
from .osrm import RoutingError, fetch_route


@api_view(["GET"])
def health(_request):
    return Response({"status": "ok"})


def home(request):
    """A tiny Leaflet page so the route and fuel stops can be seen on a map."""
    return render(request, "map.html")


@api_view(["POST", "GET"])
def route_view(request):
    """Body/query params: start, finish (each 'City, ST' or 'lat,lng').
    Optional: start_full=true to assume the tank begins full."""
    data = request.data if request.method == "POST" else request.query_params
    start_raw = (data.get("start") or "").strip()
    finish_raw = (data.get("finish") or "").strip()
    start_full = str(data.get("start_full", "true")).lower() not in ("0", "false", "no")

    if not start_raw or not finish_raw:
        return Response(
            {"error": "Provide 'start' and 'finish' (e.g. 'Chicago, IL' or '41.88,-87.63')."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    start = parse_location(start_raw)
    finish = parse_location(finish_raw)
    if start is None:
        return Response({"error": f"Could not locate start: {start_raw!r}."}, status=400)
    if finish is None:
        return Response({"error": f"Could not locate finish: {finish_raw!r}."}, status=400)

    try:
        route = fetch_route(start, finish)   # the single external call
    except RoutingError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    plan = plan_route(route, start_full=start_full)

    return Response({
        "start": {"query": start_raw, "lat": start[0], "lng": start[1]},
        "finish": {"query": finish_raw, "lat": finish[0], "lng": finish[1]},
        "route": {
            "distance_miles": plan.distance_miles,
            "duration_hours": plan.duration_hours,
            "geometry": plan.geometry,  # [[lng, lat], ...] for Leaflet/Mapbox
        },
        "fuel": {
            "feasible": plan.feasible,
            "assumption": "tank starts full" if start_full else "tank starts empty",
            "vehicle_mpg": 10,
            "vehicle_range_miles": 500,
            "total_gallons": plan.total_gallons,
            "total_fuel_cost_usd": plan.total_fuel_cost_usd,
            "stops": [
                {
                    "name": s.station.name,
                    "address": s.station.address,
                    "city": s.station.city,
                    "state": s.station.state,
                    "price_per_gallon_usd": s.station.price,
                    "lat": s.station.lat,
                    "lng": s.station.lng,
                    "distance_along_route_miles": s.distance_along_route_miles,
                    "gallons_purchased": s.gallons,
                    "cost_usd": s.cost_usd,
                }
                for s in plan.stops
            ],
            "note": plan.note,
        },
    })
