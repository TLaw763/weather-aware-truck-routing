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
cd frontend && npm run lint && npm run build
```

## Checking API keys
```bash
cd backend && uv run python scripts/check_apis.py
```
Calls each provider once and reports OK/FAIL without printing the keys.
