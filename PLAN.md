# Weather-Aware Truck Routing — Project Plan

React + Django app that gives a truck driver 3 route options, scores each one for weather risk
at the truck's ETA along the way (taking load weight into account), recommends the best one, and
shows everything on a map with a 0–48 h weather heatmap along the trip corridor.

**How it's graded:** 40% routes/weather/risk/recommendation logic · 40% UI, map and heatmap
smoothness · 15% code quality · 5% docs and Loom.
**Rule from the brief:** correctness and clarity come before extra features.

---

## 1. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Backend | Django 5 + Django REST Framework, Python 3.12 (via `uv`) | Required by the brief; DRF gives clean serializers and validation |
| Routing | **OpenRouteService** `driving-hgv` (truck profile, weight param, `alternative_routes`) — spike first; **Mapbox Directions** as fallback | Real truck routing, free tier |
| Geocoding | ORS / Photon geocode, proxied through Django | API keys stay on the server |
| Weather | **Open-Meteo** forecast API (free, no key, hourly, many coordinates per call, units in mph and inches) | Batched lookups, 16-day horizon |
| Frontend | Vite + React + TypeScript, TanStack Query, Tailwind | Fast development, typed API contracts |
| Map | **MapLibre GL** via `react-map-gl` with free vector tiles (OpenFreeMap) | GPU rendering, native heatmap layer, no per-load cost |
| Cache | Django cache (locmem in dev, Redis in prod if needed) | Weather by (lat/lon rounded to 0.1°, hour); routes by request hash |
| Tests | pytest (backend), Vitest (frontend utilities) | Most testing goes into the risk engine |
| Hosting | One Render (or Railway) service: Django serves the built React app through WhiteNoise | One URL, no CORS, simple to deploy |

## 2. Repo layout

```
weather-aware-truck-routing/
├── backend/
│   ├── config/                 # Django settings, urls, wsgi
│   ├── routing/                # app
│   │   ├── services/
│   │   │   ├── routing_client.py   # ORS/Mapbox adapter -> Route(geometry, cum_dist, cum_time)
│   │   │   ├── weather_client.py   # Open-Meteo batch + cache
│   │   │   ├── sampling.py         # checkpoints every N miles + ETA interpolation
│   │   │   ├── risk.py             # thresholds + load rules (pure functions)
│   │   │   ├── recommend.py        # ranking + "why" explanation
│   │   │   └── heatmap.py          # corridor grid + 0–48h risk matrix
│   │   ├── serializers.py, views.py, urls.py
│   │   └── tests/
│   └── pyproject.toml
├── frontend/
│   └── src/ (api/, components/Map, RouteCards, TripForm, ForecastSlider, hooks/, types/)
├── brief/                      # not committed (.gitignore)
├── PLAN.md, README.md, render.yaml
```

## 3. API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/geocode?q=` | Address autocomplete |
| POST | `/api/trips/plan` | `{origin, destination, departure_at, load_lbs, interval_mi: 10\|25\|50}` → 3 routes with checkpoints, summaries and the recommendation |
| POST | `/api/trips/heatmap` | `{route_geometries or trip_id, start_at}` → corridor grid points × 49 hourly risk values |

The heatmap has its own endpoint so the routes can appear right away while the heatmap loads after them.

## 4. Core logic (the 40% part)

### 4.1 Routes
- Ask for 3 alternatives with the HGV profile and the load weight.
- **Known risk:** the public ORS API only returns `alternative_routes` for shorter trips (about 100 km).
  Spike this on day 1. If it fails: use Mapbox `alternatives=true` (up to 3 routes), and if we
  still get fewer than 3, **make extra routes with a via-point** pushed sideways from the
  midpoint (±15–25% of the trip length) and drop near-duplicates (>85% overlap).
- Convert every route to a single internal shape: polyline points, cumulative distance (mi),
  and cumulative time (s), using the provider's per-segment durations so the ETA follows real
  speeds rather than an average.

### 4.2 Checkpoints and ETA
- Interval is 10, 25 or 50 mi, picked by the user (default 25). Interpolate positions along the
  polyline at every multiple of N, and always include the origin and destination.
- `eta = departure_at + interpolated cumulative_time(distance)`.
- Weather is read at the **forecast hour closest to the ETA**, or interpolated linearly between
  the two surrounding hours (decide during build; interpolation is smoother).
- Each checkpoint stands for the stretch of road around it (half the gap on each side). Those
  miles are added to its risk level.
- Validation: departure must be within the forecast horizon (about 16 days minus trip duration).

### 4.3 Risk classification (`risk.py`, pure, fully table-tested)
Levels: `LOW=0, MODERATE=1, HIGH=2, SEVERE=3, NO_TRAVEL=4`.

| Metric | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–<35 | 35–<45 | 45–<55 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–<0.25 | 0.25–<0.50 | 0.50–≤1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–<1.0 | 1.0–<2.0 | 2.0–≤3.0 | >3.0 |

**Load rules** (raise the level, never lower it):
- wind ≥55 → No Travel, whatever the load
- wind 45–54 and load >30,000 lb → No Travel
- wind 35–44 and load >40,000 lb → Severe

Checkpoint level = max(wind level after load rules, rain level, snow level). Keep the factor
that drove the level so the UI can show it (for example "High — wind 38 mph").

**Assumptions to write down in the README:**
- The brief's ranges touch at the edges (0.25 appears in both Moderate and High). The lower
  bound counts as the higher level; the top of the Severe range is inclusive because the No
  Travel column is written as ">".
- Rain = Open-Meteo `rain + showers`; snow = `snowfall` converted to in/hr; wind = sustained
  10 m wind speed (gusts shown in the popup, not scored, unless we decide otherwise).

### 4.4 Recommendation (`recommend.py`)
Sort routes by the key:
1. **No Travel miles** (added: any route with No Travel is shown as "not recommended / blocked")
2. Severe miles
3. High miles
4. Distance-weighted average risk score
5. Travel time

If all 3 routes have No Travel segments, still rank them, show a clear warning, and suggest a
later departure (this could be a stretch goal: "first departure hour with no No Travel").
Return a readable **reason** ("Route B: 0 severe miles vs 42 on A; 18 min slower").

### 4.5 Corridor heatmap
- Take the bounding box of all 3 routes plus a buffer, build a grid (~15–25 mi spacing, at most
  about 300–400 points), and **keep only points within ~30 mi of any route** so it forms a
  corridor rather than a rectangle.
- Get 48 h of hourly data for every point in batched Open-Meteo calls, classify with the same
  `risk.py` (using the user's load), and return compact arrays: `points[[lng,lat]]`,
  `risk[point][hour]` (plus raw values for tooltips).

## 5. UI (the other 40%)

- **Left panel:** trip form (origin/destination with autocomplete, date/time picker, load in lb,
  interval toggle 10/25/50), then 3 **route cards** (distance, duration, severe/high/no-travel
  miles, average risk bar, "Recommended" badge and reason). Hovering or clicking a card
  highlights its route.
- **Map:** 3 route lines (selected one bold, others faded), risk-coloured line segments
  between checkpoints, checkpoint circles (colour = level) with popups (ETA, wind/rain/snow,
  the factor behind the level), and origin/destination markers.
- **Heatmap and slider:** MapLibre `heatmap` (or circle) layer under the routes. All 49 hours
  load once; moving the slider only changes the paint expression (`["get", "h"+hour]`), so
  **nothing is fetched again and the GeoJSON is not reuploaded**. That keeps it smooth. Play
  button, label with the hour as a clock time, and a marker for "truck position at this hour"
  on the selected route (cheap to add, demos well).
- Performance: memoise GeoJSON, use one source per layer, debounce the slider with rAF, and
  load the heatmap lazily after the routes.
- Loading and error states, mobile layout that works, and a colour-blind-safe risk palette with
  a legend.

## 6. Milestones

| # | Work | Output |
|---|---|---|
| 0 | Repo, scaffolding (Django + Vite), env/keys, CI (lint + test) | Hello-world on both ends |
| 1 | **Spike:** ORS alternatives on a long trip (e.g. Dallas→Denver), Open-Meteo batch | Choice of routing provider |
| 2 | `risk.py` + `sampling.py` + `recommend.py` with unit tests (boundaries, load rules, ties) | Tested logic |
| 3 | `/api/trips/plan` end to end | JSON for 3 routes |
| 4 | Frontend: form, map, routes, checkpoints, cards | Main flow working |
| 5 | Heatmap endpoint, slider layer, truck-position marker | Heatmap |
| 6 | Polish: caching, errors, loading, responsive, legend | |
| 7 | Deploy on Render, README (setup, architecture, assumptions), Loom script | Deliverables |

## 7. Deliverables checklist
- [ ] GitHub repo (clean history, README with setup steps, architecture, and assumptions)
- [ ] Hosted app URL
- [ ] 5–10 min Loom: demo → logic walkthrough (risk.py, recommend.py) → trade-offs

## 8. Open decisions
- Public or private GitHub repo (a private repo means adding reviewers as collaborators)
- Weather at the nearest forecast hour, or interpolated between hours
- Whether wind gusts count toward the risk level
- Check for an assessment deadline and time box
