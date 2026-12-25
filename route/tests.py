# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
"""Unit tests for the geocoder and the fuel-stop optimizer. The optimizer tests
use synthetic routes and stations so they run offline with no network call."""
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from route import optimizer
from route.geo import geocode_city, haversine_miles, parse_location
from route.stations import Station


def line(distance_miles, n=400):
    """A straight west-east route of a given length as OSRM [lng,lat] points,
    near the equator where 1 deg lng is ~69 mi so geometry distance ~ requested."""
    deg = distance_miles / 69.0
    return [[deg * i / (n - 1), 0.0] for i in range(n)]


def at(pos_miles, price, sid):
    """A station sitting exactly on the synthetic route at pos_miles."""
    lng = pos_miles / 69.0
    return Station(sid, f"S{sid}", "addr", "City", "TX", price, 0.0, lng)


class GeoTests(TestCase):
    def test_geocode_known_city(self):
        self.assertIsNotNone(geocode_city("Chicago", "IL"))
        self.assertIsNotNone(geocode_city("Dallas", "TX"))

    def test_parse_latlng_and_city(self):
        self.assertEqual(parse_location("41.5, -87.6"), (41.5, -87.6))
        self.assertIsNotNone(parse_location("Dallas, TX"))
        self.assertIsNone(parse_location("Nowhereville, ZZ"))

    def test_haversine_roughly_right(self):
        # Chicago -> Dallas is ~800 mi great-circle.
        d = haversine_miles((41.88, -87.63), (32.78, -96.80))
        self.assertTrue(750 < d < 850)


class OptimizerTests(TestCase):
    def _plan(self, distance, stations, start_full=False):
        route = {"distance_miles": distance, "duration_hours": distance / 60, "geometry": line(distance)}
        with mock.patch("route.optimizer.stations_near_point",
                        side_effect=lambda lat, lng, r: [s for s in stations
                                                         if abs(s.lng * 69.0 - lng * 69.0) <= r]):
            return optimizer.plan_route(route, start_full=start_full)

    def test_single_tank_no_stop_when_full(self):
        plan = self._plan(300, [at(100, 3.0, "a")], start_full=True)
        self.assertEqual(plan.stops, [])
        self.assertEqual(plan.total_fuel_cost_usd, 0.0)

    def test_buys_all_fuel_when_empty(self):
        # 300 mi trip, empty start, one cheap station near the start.
        plan = self._plan(300, [at(10, 2.0, "a")], start_full=False)
        self.assertTrue(plan.feasible)
        self.assertEqual(len(plan.stops), 1)
        # 300 mi / 10 mpg = 30 gal * $2 = $60.
        self.assertAlmostEqual(plan.total_fuel_cost_usd, 60.0, delta=0.5)
        self.assertAlmostEqual(plan.total_gallons, 30.0, delta=0.2)

    def test_prefers_cheaper_station_within_range(self):
        # Two stations both reachable from empty start within 500 mi; the
        # optimizer should buy the bulk of fuel at the cheaper one.
        plan = self._plan(400, [at(10, 4.0, "exp"), at(60, 2.0, "cheap")], start_full=False)
        spent_at = {s.station.opis_id: s.cost_usd for s in plan.stops}
        self.assertIn("cheap", spent_at)
        # Most of the money should be spent at the cheap station.
        self.assertGreater(spent_at.get("cheap", 0), spent_at.get("exp", 0))

    def test_requires_multiple_stops_beyond_range(self):
        # 900 mi trip needs at least two fill-ups (range 500).
        stations = [at(p, 3.0, f"s{p}") for p in (20, 300, 480, 700, 860)]
        plan = self._plan(900, stations, start_full=False)
        self.assertTrue(plan.feasible)
        self.assertGreaterEqual(len(plan.stops), 2)
        # Every gap the car drives must be within range.
        positions = [0.0] + [s.distance_along_route_miles for s in plan.stops] + [900.0]
        gaps = [b - a for a, b in zip(positions, positions[1:])]
        self.assertTrue(all(g <= 500 + 1e-6 for g in gaps))

    def test_infeasible_when_gap_too_large(self):
        # A 900 mi trip with the only stations clustered at the start is
        # infeasible within a 500 mi range.
        plan = self._plan(900, [at(10, 3.0, "a"), at(50, 3.0, "b")], start_full=False)
        self.assertFalse(plan.feasible)


class ApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_missing_params(self):
        self.assertEqual(self.client.post("/api/route", {}, format="json").status_code, 400)

    def test_full_flow_mocked_routing(self):
        route = {"distance_miles": 900.0, "duration_hours": 14.0, "geometry": line(900)}
        stations = [at(p, 3.0, f"s{p}") for p in (300, 480, 700, 860)]
        with mock.patch("route.views.fetch_route", return_value=route), \
             mock.patch("route.optimizer.stations_near_point",
                        side_effect=lambda lat, lng, r: [s for s in stations
                                                         if abs(s.lng * 69.0 - lng * 69.0) <= r]):
            resp = self.client.post("/api/route",
                                    {"start": "Chicago, IL", "finish": "Dallas, TX"}, format="json")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["route"]["distance_miles"], 900.0)
        self.assertTrue(body["fuel"]["feasible"])
        self.assertEqual(body["fuel"]["assumption"], "tank starts full")
        self.assertGreater(body["fuel"]["total_fuel_cost_usd"], 0)
