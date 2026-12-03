"""Check the third-party API keys in .env and what each provider returns.

Usage:  uv run python scripts/check_apis.py
Never prints the keys themselves.
"""

import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
ORS_KEY = os.environ.get("ORS_API_KEY", "")
MAPBOX_TOKEN = os.environ.get("MAPBOX_TOKEN", "")

# lng, lat
DALLAS = (-96.7970, 32.7767)
DENVER = (-104.9903, 39.7392)
FORT_WORTH = (-97.3308, 32.7555)
TIMEOUT = 30
results: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"[{'OK' if ok else 'FAIL'}] {name}: {detail}")


def err(res: requests.Response) -> str:
    try:
        body = res.json()
    except ValueError:
        return f"HTTP {res.status_code}"
    msg = body.get("error") or body.get("message") or body
    if isinstance(msg, dict):
        msg = msg.get("message", msg)
    return f"HTTP {res.status_code}: {str(msg)[:200]}"


def ors_geocode() -> None:
    res = requests.get(
        "https://api.heigit.org/pelias/v1/autocomplete",
        params={"api_key": ORS_KEY, "text": "Denver, CO", "boundary.country": "US"},
        timeout=TIMEOUT,
    )
    if res.ok and res.json().get("features"):
        f = res.json()["features"][0]
        record("ORS geocode", True, f"{f['properties']['label']} @ {f['geometry']['coordinates']}")
    else:
        record("ORS geocode", False, err(res))


def ors_routes(name: str, start, end) -> None:
    body = {
        "coordinates": [start, end],
        "alternative_routes": {"target_count": 3, "weight_factor": 1.6, "share_factor": 0.6},
        "options": {"vehicle_type": "hgv", "profile_params": {"restrictions": {"weight": 18}}},
        "units": "mi",
    }
    res = requests.post(
        "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson",
        json=body,
        headers={"Authorization": ORS_KEY},
        timeout=TIMEOUT,
    )
    if not res.ok:
        record(name, False, err(res))
        return
    feats = res.json()["features"]
    summary = ", ".join(
        f"{f['properties']['summary']['distance']:.0f} mi / "
        f"{f['properties']['summary']['duration'] / 3600:.1f} h"
        for f in feats
    )
    record(name, True, f"{len(feats)} route(s): {summary}")


def mapbox_routes() -> None:
    coords = f"{DALLAS[0]},{DALLAS[1]};{DENVER[0]},{DENVER[1]}"
    res = requests.get(
        f"https://api.mapbox.com/directions/v5/mapbox/driving/{coords}",
        params={
            "access_token": MAPBOX_TOKEN,
            "alternatives": "true",
            "geometries": "geojson",
            "overview": "full",
            "annotations": "duration,distance",
        },
        timeout=TIMEOUT,
    )
    if not res.ok:
        record("Mapbox routes Dallas→Denver", False, err(res))
        return
    routes = res.json()["routes"]
    summary = ", ".join(
        f"{r['distance'] / 1609.34:.0f} mi / {r['duration'] / 3600:.1f} h" for r in routes
    )
    record("Mapbox routes Dallas→Denver", True, f"{len(routes)} route(s): {summary}")


def mapbox_geocode() -> None:
    res = requests.get(
        "https://api.mapbox.com/search/geocode/v6/forward",
        params={"access_token": MAPBOX_TOKEN, "q": "Denver, CO", "country": "us", "limit": 1},
        timeout=TIMEOUT,
    )
    if res.ok and res.json().get("features"):
        f = res.json()["features"][0]
        record("Mapbox geocode", True, f"{f['properties']['full_address']}")
    else:
        record("Mapbox geocode", False, err(res))


def open_meteo() -> None:
    pts = [DALLAS, FORT_WORTH, DENVER]
    res = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": ",".join(str(p[1]) for p in pts),
            "longitude": ",".join(str(p[0]) for p in pts),
            "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "forecast_hours": 48,
            "timezone": "UTC",
        },
        timeout=TIMEOUT,
    )
    if not res.ok:
        record("Open-Meteo batch", False, err(res))
        return
    data = res.json()
    data = data if isinstance(data, list) else [data]
    h = data[0]["hourly"]
    record(
        "Open-Meteo batch",
        True,
        f"{len(data)} locations x {len(h['time'])} hours; "
        f"Dallas now: wind {h['wind_speed_10m'][0]} mph, rain {h['rain'][0]} in, "
        f"snow {h['snowfall'][0]} {data[0]['hourly_units']['snowfall']}",
    )


def main() -> int:
    if ORS_KEY:
        ors_geocode()
        ors_routes("ORS truck routes Dallas→Fort Worth (short)", DALLAS, FORT_WORTH)
        ors_routes("ORS truck routes Dallas→Denver (long)", DALLAS, DENVER)
    else:
        record("ORS", False, "ORS_API_KEY not set")
    if MAPBOX_TOKEN:
        mapbox_geocode()
        mapbox_routes()
    else:
        record("Mapbox", False, "MAPBOX_TOKEN not set")
    open_meteo()
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
