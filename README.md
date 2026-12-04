# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver pick the safest route by weighing weather
along the way (at the truck's ETA), load weight, and travel time.

> Work in progress.

## Stack
- **Backend:** Django 5 + Django REST Framework (Python 3.12, managed with [uv](https://docs.astral.sh/uv/))
- **Frontend:** React + TypeScript (Vite), MapLibre GL, TanStack Query, Tailwind
- **Data:** OpenRouteService (truck routing, geocoding), Open-Meteo (hourly forecast), OpenFreeMap (tiles)

## Running locally

```bash
# Backend — http://127.0.0.1:8000
cd backend
cp .env.example .env        # add your ORS_API_KEY
uv sync
uv run python manage.py runserver

# Frontend — http://localhost:5173 (proxies /api to the backend)
cd frontend
npm install
npm run dev
```

## Tests
```bash
cd backend && uv run pytest
cd frontend && npm run lint && npm test && npm run build
```

## API
| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/geocode?q=Denver` | Address suggestions (US) |
| POST | `/api/trips/plan` | 3 truck routes with checkpoints, weather at ETA, risk and a recommendation |
| POST | `/api/trips/heatmap` | Risk on a grid around the routes for each hour, +0 to +48 h (for the map's time slider) |

```json
POST /api/trips/plan
{
  "origin": {"label": "Dallas, TX", "lng": -96.797, "lat": 32.7767},
  "destination": {"label": "Denver, CO", "lng": -104.9903, "lat": 39.7392},
  "departure_at": "2026-12-04T14:00:00-06:00",
  "load_lbs": 45000,
  "interval_mi": 25,
  "score_gusts": false
}
```

## Checking API keys
```bash
cd backend && uv run python scripts/check_apis.py
```
Calls each provider once and reports OK/FAIL without printing the keys.
