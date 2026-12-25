# 5-minute Loom script (for Lakshay to record)

Open: the Leaflet map at http://127.0.0.1:8000/ and Postman side by side.

1. **What it does (30s).** "Given a start and finish in the US, it returns the
   driving route and the cheapest places to fuel up for a 500-mile-range truck
   at 10 mpg, using the OPIS price file you sent."
2. **Demo in Postman (90s).** Run "Chicago -> Dallas (full tank)". Point out:
   distance ~961 mi, 4 stops, each a real station on the route, total ~$133.
   Then run the "price ALL fuel" variant -> ~$280, 96 gal — explain you handled
   the ambiguity in "total money spent on fuel" and exposed both.
3. **Map (30s).** Switch to the browser, show the route line and green fuel-stop
   markers; click one to show price/gallons.
4. **Code tour (2m).** `osrm.py` — the single external call. `geo.py` — offline
   geocoding from the Census gazetteer (no geocoding API). `stations.py` — load
   + grid-index the 8k stations. `optimizer.py` — the gas-station greedy; read
   the docstring explaining why it's optimal. `views.py` — the endpoint.
5. **Close (30s).** "One API call, ~2s response, 11 tests pass, and it reports
   infeasible honestly when the price file has no station within range."
