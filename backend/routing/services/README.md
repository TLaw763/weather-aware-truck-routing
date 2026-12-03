Business logic lives here as plain Python (no Django imports), so it is easy to unit-test:

- `routing_client.py` — routing provider adapter → common Route shape (milestone 1–3)
- `weather_client.py` — Open-Meteo batch fetch + cache
- `sampling.py` — checkpoints every N miles + ETA interpolation
- `forecast.py` — which hourly forecast value applies at an ETA (instant vs hourly totals)
- `risk.py` — brief's thresholds + load rules
- `recommend.py` — ranking + explanation
- `heatmap.py` — corridor grid + 0–48 h risk matrix (milestone 5)
