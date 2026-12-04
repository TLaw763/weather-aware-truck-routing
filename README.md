# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver pick the safest of three routes. It weighs the
weather the truck will meet at each point **at the time it gets there**, its load weight, and
travel time.

**Live app:** https://watr.enigmic.co.za · **Walkthrough:** _Loom link added at submission_

![Trip plan: three routes coloured by risk, with the 48-hour area forecast and the truck position](docs/screenshot.png)

## What it does

1. Enter an origin, a destination (with autocomplete), a departure time, the load weight, and how
   often to check the weather (every 10, 25 or 50 miles).
2. The backend gets **three truck routes** (OpenRouteService `driving-hgv`, which takes the truck's
   weight into account), places checkpoints along each, works out when the truck reaches each
   checkpoint, and fetches the hourly forecast for that point and hour.
3. Each checkpoint gets a risk level (Low → No Travel) from the wind, rain, snow and load rules.
   Routes are ranked, and the safest is recommended with a one-line reason.
4. The map shows the routes coloured by risk, checkpoint details on hover, and a **0–48 hour time
   slider**. The slider shades the area around the routes by risk for that hour, and a truck marker
   shows where the truck would be at that time.

## Architecture

```
React (Vite, TypeScript)                    Django + DRF (Python 3.12)
┌──────────────────────────┐   /api/*     ┌──────────────────────────────────────────────┐
│ TripForm, PlaceInput     │ ───────────► │ views.py      validation, caching, throttles │
│ RouteCards, RiskBar      │              │ services/  (plain Python, no Django imports) │
│ MapView (MapLibre GL)    │              │   planner.py     orchestrates one plan       │
│ TimeSlider               │              │   routing_client ORS hgv (+ Mapbox fallback) │
│ TanStack Query           │              │   weather_client Open-Meteo, batched, cached │
└──────────────────────────┘              │   sampling.py    checkpoints + ETAs          │
                                          │   forecast.py    which forecast hour applies │
                                          │   risk.py        thresholds + load rules     │
                                          │   recommend.py   ranking + reason            │
                                          │   heatmap.py     corridor grid × 49 hours    │
                                          └──────────────────────────────────────────────┘
```

In production, Django serves both the API and the built React app (WhiteNoise) from one process
behind one URL.

## How risk is scored

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25 – < 35 | 35 – < 45 | 45 – < 55 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10 – < 0.25 | 0.25 – < 0.50 | 0.50 – 1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5 – < 1.0 | 1.0 – < 2.0 | 2.0 – 3.0 | > 3.0 |

Load rules only ever **raise** the wind level: wind ≥ 55 mph is No Travel for any load; 45–54 mph
with a load over 30,000 lb is No Travel; 35–44 mph with a load over 40,000 lb is Severe. A
checkpoint's level is the worst of wind (after the load rules), rain and snow, and the UI shows
which factor set it.

**Ranking:** fewest No Travel miles, then Severe miles, then High miles, then the lowest average
risk, then the shortest drive time. Miles are compared to 0.1 mi and average risk to 0.01.

## Assumptions and decisions

- **Shared edges in the brief's ranges** (e.g. 0.25 in/hr appears under both Moderate and High)
  go to the higher level. The top of Severe is inclusive for rain and snow, because No Travel is
  written as ">".
- **"Wind" means sustained wind.** An optional *Score gusts* toggle uses the higher of sustained
  wind and gusts for both the thresholds and the load rules. That's stricter, and closer to what
  tips a high-sided trailer. Gusts are always shown.
- **Which forecast hour applies:** wind uses the hourly value nearest the ETA. Rain and snow are
  hourly totals, so a truck passing at 14:20 uses the 14:00–15:00 total. A short burst isn't
  averaged away.
- **ETAs follow the road:** each routing step's duration is spread over its points by distance, so
  the truck is slower in cities and faster on interstates. ETAs assume no rest breaks (the drive
  time comes straight from the routing engine).
- **Three routes:** ORS only offers native alternatives under 100 km. For longer trips the app takes
  the fastest truck route plus detours through points set sideways from the midpoint. A detour is
  kept only if it's at most 60% slower than the fastest, overlaps the chosen routes less than 85%,
  and has no dead-end spur.
- **Truck weight sent to ORS:** 35,000 lb tare plus the entered load (load capped at 80,000 lb).
- **Each checkpoint covers half the gap to its neighbours**, so the checkpoints' miles add up to the
  route length used in the ranking.
- **Area forecast (time slider):** a grid of at most 180 points within about 35 mi of any route,
  scored with the same rules for every hour from departure to +48 h.
- **Caching and limits:** plans are cached for 10 min, geocoding for 24 h, and forecasts per point
  for 30 min. Each client is limited (30 plans/hour by default) to protect the free API quotas.

## Data sources

| | Used for | Notes |
|---|---|---|
| [OpenRouteService](https://openrouteservice.org/) (HeiGIT) | Truck routing (`driving-hgv`), geocoding | Free key, 2,000 routes/day |
| [Open-Meteo](https://open-meteo.com/) | Hourly wind, gusts, rain, showers, snowfall | No key. Each location counts as a call (10,000/day) |
| [Mapbox](https://www.mapbox.com/) | Fallback routing and geocoding | Optional |
| [OpenFreeMap](https://openfreemap.org/) | Map tiles | No key |

## Running locally

```bash
# Backend: http://127.0.0.1:8000
cd backend
cp .env.example .env        # add your ORS_API_KEY
uv sync
uv run python manage.py runserver

# Frontend: http://localhost:5173 (proxies /api to the backend)
cd frontend
npm install
npm run dev
```

Check the API keys with `cd backend && uv run python scripts/check_apis.py`. It calls each provider
once and reports OK/FAIL without printing the keys.

## Tests

```bash
cd backend && uv run ruff check . && uv run pytest        # 151 tests
cd frontend && npm run lint && npm test && npm run build
```

CI (GitHub Actions) runs all of these on every push.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness check |
| GET | `/api/geocode?q=Denver` | Address suggestions (US) |
| POST | `/api/trips/plan` | 3 truck routes with checkpoints, weather at the ETA, risk, and a recommendation |
| POST | `/api/trips/heatmap` | Risk on a grid around the routes for each hour, +0 to +48 h |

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

The response shapes are typed in `frontend/src/types/api.ts`.

## Deployment

One process on a Linux host, published through a Cloudflare Tunnel (no open ports). The files are
in `deploy/`:

```bash
git clone https://github.com/TLaw763/weather-aware-truck-routing.git && cd weather-aware-truck-routing
./deploy/deploy.sh          # first run creates ~/.config/weather-routing/app.env: fill it in, run again
```

`deploy.sh` builds the frontend, installs the backend, and (re)starts a systemd user service
running gunicorn on `127.0.0.1:$PORT`. `cloudflared-ingress.example.yml` shows the tunnel rule that
maps the public hostname to that port.
