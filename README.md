# Fuel Route API

A Django REST API that, given a start and finish inside the USA, returns the
driving route plus the cheapest set of fuel stops along it, and the total fuel
cost — for a vehicle with a **500-mile range** doing **10 miles per gallon**,
using the supplied truck-stop price list.

> Copyright © 2026 Lakshay Jain. Provided for evaluation only — see `LICENSE`.

## Design in one line

One outbound call. The route geometry is fetched **once** from the free OSRM
demo server; everything else (geocoding the ~8k fuel stations, finding the ones
on the route, and choosing the cheapest stops) happens locally, so a coast-to-
coast plan returns in ~2 seconds.

- **Routing/map:** [OSRM](https://project-osrm.org/) public server — free, no key.
  Exactly **one** request per plan (the brief allows one to three).
- **Geocoding:** offline, from the US Census Gazetteer shipped in `data/gaz/`,
  so no geocoding API is needed. Fuel-station cities are matched to coordinates
  there (~88% of all rows, ~100% of the US rows that matter).
- **Front end:** `GET /` serves a small Leaflet map so you can see the route and
  the fuel stops (green markers) without Postman.

## The fuel-stop algorithm

A station is usable if it lies within 5 miles of the route; its position is the
distance travelled along the route to reach it. We are always standing at a fuel
node, and apply the classic optimal **gas-station greedy**:

- if a cheaper station is reachable on the current tank, buy *just enough* to
  coast there;
- otherwise fill the tank and drive to the cheapest station within range,
  carrying the locally-cheapest fuel as far as it goes.

With a fixed trip distance this minimises the total fuel bill while never letting
any leg exceed the 500-mile range.

### The one modelling choice worth calling out

"Total money spent on fuel" is ambiguous, so the API supports both readings:

- **`start_full` (default, true):** you leave with a full tank and we price only
  the refuels you make *en route*. Every stop is a real station on the road.
- **`start_full=false`:** price **all** the fuel the trip burns (`distance / 10`
  gallons). Useful if you want the total cost of fuel for the whole journey.

If no station is within range of a stretch (e.g. the price file is very sparse in
California), the API returns `feasible: false` with an explanation rather than
inventing a stop.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate        # Django internals only; no domain models
python manage.py runserver
# open http://127.0.0.1:8000/  for the map, or call the API:
```

```bash
curl -s -X POST http://127.0.0.1:8000/api/route \
  -H 'Content-Type: application/json' \
  -d '{"start":"Chicago, IL","finish":"Dallas, TX"}' | python -m json.tool
```

`start` / `finish` accept `"City, ST"` or `"lat,lng"`. Optional `start_full`.

### Example response (trimmed)

```json
{
  "route": { "distance_miles": 961.48, "duration_hours": 17.08, "geometry": [[lng,lat], …] },
  "fuel": {
    "feasible": true,
    "assumption": "tank starts full",
    "total_gallons": 46.15,
    "total_fuel_cost_usd": 133.23,
    "stops": [
      { "name": "HUCKS FOOD & FUEL #379", "city": "Marion", "state": "IL",
        "price_per_gallon_usd": 2.929, "distance_along_route_miles": 313.1,
        "gallons_purchased": 29.02, "cost_usd": 85.01, "lat": …, "lng": … }
    ]
  }
}
```

## Tests

```bash
python manage.py test
```

Covers geocoding, the optimizer (cheapest-station choice, multi-stop routes,
range feasibility) and the API, all offline (routing is mocked).

## Layout

| file | role |
|---|---|
| `route/osrm.py` | the single routing call |
| `route/geo.py` | offline geocoding + geometry maths |
| `route/stations.py` | load + grid-index the price file |
| `route/optimizer.py` | the cheapest-fuel-stops algorithm |
| `route/views.py` | the `/api/route` endpoint |
| `route/templates/map.html` | Leaflet map UI |
