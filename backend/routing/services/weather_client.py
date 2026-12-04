"""Open-Meteo hourly forecasts for many points at once.

One request takes a list of coordinates, so all checkpoints of all routes are fetched in a few
batched calls (in parallel). Results are cached per point and time window.
Units: wind in mph, rain/showers/snowfall in inches per hour (totals for the preceding hour).
"""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import requests

from .sampling import LngLat

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
FORECAST_DAYS = 16  # Open-Meteo's maximum
CHUNK_SIZE = 50  # locations per request, keeps URLs short
TIMEOUT_S = 30
CACHE_TTL_S = 30 * 60
HOUR = timedelta(hours=1)


class WeatherError(Exception):
    pass


class Cache(Protocol):  # the subset of Django's cache API we use
    def get_many(self, keys: list[str]) -> dict[str, Any]: ...
    def set_many(self, data: dict[str, Any], timeout: int | None = ...) -> Any: ...


@dataclass(frozen=True, slots=True)
class HourlySeries:
    first_hour: datetime  # UTC timestamp of index 0
    wind_mph: list[float]
    gust_mph: list[float]
    rain_in: list[float]  # rain + showers
    snow_in: list[float]

    def __len__(self) -> int:
        return len(self.wind_mph)


def floor_hour(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def _num(values: list[float | None]) -> list[float]:
    # Open-Meteo returns null for hours a model doesn't cover; treat as no weather.
    return [float(v) if v is not None else 0.0 for v in values]


def parse_location(loc: dict) -> HourlySeries:
    h = loc["hourly"]
    first = datetime.fromisoformat(h["time"][0]).replace(tzinfo=UTC)
    rain = [a + b for a, b in zip(_num(h["rain"]), _num(h["showers"]), strict=True)]
    return HourlySeries(first, _num(h["wind_speed_10m"]), _num(h["wind_gusts_10m"]), rain,
                        _num(h["snowfall"]))  # fmt: skip


def _round_point(p: LngLat) -> LngLat:
    # ~1 km: well inside one forecast grid cell, and lets nearby repeats share a cache entry
    return (round(p[0], 2), round(p[1], 2))


class WeatherClient:
    def __init__(self, cache: Cache | None = None):
        self.cache = cache

    def hourly(
        self, points: Sequence[LngLat], start: datetime, end: datetime
    ) -> list[HourlySeries]:
        """Hourly series covering start..end for each point, in the same order as points."""
        start_h = floor_hour(start)
        end_h = floor_hour(end) + HOUR  # +1: precipitation totals are stamped at the hour's end
        window = f"{start_h:%Y%m%d%H}-{end_h:%Y%m%d%H}"
        rounded = [_round_point(p) for p in points]
        keys = [f"wx:{lng}:{lat}:{window}" for lng, lat in rounded]
        unique = dict(zip(keys, rounded, strict=True))

        found: dict[str, HourlySeries] = self.cache.get_many(list(unique)) if self.cache else {}
        missing = [k for k in unique if k not in found]
        if missing:
            chunks = [missing[i : i + CHUNK_SIZE] for i in range(0, len(missing), CHUNK_SIZE)]
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = pool.map(
                    lambda chunk: self._fetch([unique[k] for k in chunk], start_h, end_h), chunks
                )
                fetched = {
                    k: s
                    for chunk, series in zip(chunks, results, strict=True)
                    for k, s in zip(chunk, series, strict=True)
                }
            if self.cache:
                self.cache.set_many(fetched, timeout=CACHE_TTL_S)
            found.update(fetched)
        return [found[k] for k in keys]

    @staticmethod
    def _fetch(points: list[LngLat], start_h: datetime, end_h: datetime) -> list[HourlySeries]:
        params = {
            "latitude": ",".join(str(p[1]) for p in points),
            "longitude": ",".join(str(p[0]) for p in points),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "start_hour": f"{start_h:%Y-%m-%dT%H:%M}",
            "end_hour": f"{end_h:%Y-%m-%dT%H:%M}",
        }
        try:
            res = requests.get(OPEN_METEO_URL, params=params, timeout=TIMEOUT_S)
        except requests.RequestException as exc:
            raise WeatherError("Weather service is unreachable.") from exc
        if res.status_code == 429:
            raise WeatherError("The weather service is busy (rate limit). Try again in a minute.")
        if not res.ok:
            try:
                reason = res.json().get("reason", "")
            except ValueError:
                reason = ""
            raise WeatherError(f"Weather service error (HTTP {res.status_code}). {reason}".strip())
        data = res.json()
        locations = data if isinstance(data, list) else [data]
        if len(locations) != len(points):
            raise WeatherError("Weather service returned an unexpected number of locations.")
        return [parse_location(loc) for loc in locations]
