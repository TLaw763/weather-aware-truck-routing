Business logic lives here as plain Python (no Django imports), so it is easy to unit-test:

- `routing_client.py` — ORS truck routing (+ detour alternatives), geocoding, Mapbox fallback
- `weather_client.py` — Open-Meteo batched hourly forecasts + cache
- `geometry.py` — simplify lines, slice by mileage, route overlap/backtrack checks
- `planner.py` — ties it together: routes → checkpoints → weather at ETA → risk → recommendation
- `sampling.py` — checkpoints every N miles + ETA interpolation
- `forecast.py` — which hourly forecast value applies at an ETA (instant vs hourly totals)
- `risk.py` — brief's thresholds + load rules
- `recommend.py` — ranking + explanation
- `heatmap.py` — corridor grid + 0–48 h risk matrix (milestone 5)
