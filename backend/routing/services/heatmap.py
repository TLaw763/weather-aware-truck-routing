"""Risk over the whole route corridor, hour by hour for the next 48 hours.

The map's time slider needs, for each hour, a risk level at points around the routes, not only
on them. We lay a regular grid (equal spacing in miles) over the routes' bounding box, keep the
grid points within BUFFER_MI of any route (a corridor, not a rectangle), fetch one hourly
forecast per point and score each hour with the same rules as the checkpoints.

If the corridor has more than MAX_POINTS points (long trips), the spacing grows until it fits,
which keeps the forecast calls and the response size bounded.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .forecast import accumulated_index, instant_index
from .geometry import sample_every
from .risk import classify
from .sampling import LngLat, cumulative_distances, haversine_mi
from .weather_client import HOUR, WeatherClient, floor_hour

HOURS = 48  # slider range: +0h .. +48h
BUFFER_MI = 35.0
MIN_SPACING_MI = 20.0
# Open-Meteo bills a multi-location request as one call per location (free tier: 600/min,
# 5,000/h, 10,000/day), so this cap is what one area forecast costs at most.
MAX_POINTS = 180
SAMPLE_STEP_MI = 5.0
MI_PER_DEG_LAT = 69.0
NO_DATA = -1  # hour outside the forecast


@dataclass(frozen=True, slots=True)
class Corridor:
    points: list[LngLat]
    spacing_mi: float


def _route_samples(routes: Sequence[Sequence[LngLat]]) -> list[LngLat]:
    samples: list[LngLat] = []
    for coords in routes:
        if len(coords) >= 2:
            samples.extend(sample_every(coords, cumulative_distances(coords), SAMPLE_STEP_MI))
        samples.append(coords[-1])
    return samples


def _grid_near(samples: list[LngLat], spacing_mi: float, buffer_mi: float) -> list[LngLat]:
    """Grid points within buffer_mi of any sample, ordered south-west to north-east."""
    lats = [p[1] for p in samples]
    mid_lat = (min(lats) + max(lats)) / 2
    dlat = spacing_mi / MI_PER_DEG_LAT
    dlng = spacing_mi / (MI_PER_DEG_LAT * max(math.cos(math.radians(mid_lat)), 0.2))
    lng0 = min(p[0] for p in samples)
    lat0 = min(lats)
    reach = math.ceil(buffer_mi / spacing_mi) + 1  # cells to check around each sample

    keep: set[tuple[int, int]] = set()
    for lng, lat in samples:
        ci, cj = round((lat - lat0) / dlat), round((lng - lng0) / dlng)
        for i in range(ci - reach, ci + reach + 1):
            for j in range(cj - reach, cj + reach + 1):
                if (i, j) in keep:
                    continue
                if haversine_mi((lng, lat), (lng0 + j * dlng, lat0 + i * dlat)) <= buffer_mi:
                    keep.add((i, j))
    return [(round(lng0 + j * dlng, 4), round(lat0 + i * dlat, 4)) for i, j in sorted(keep)]


def corridor_grid(
    routes: Sequence[Sequence[LngLat]],
    *,
    spacing_mi: float = MIN_SPACING_MI,
    buffer_mi: float = BUFFER_MI,
    max_points: int = MAX_POINTS,
) -> Corridor:
    samples = _route_samples(routes)
    if not samples:
        raise ValueError("no route geometry")
    while True:
        points = _grid_near(samples, spacing_mi, buffer_mi)
        if len(points) <= max_points:
            return Corridor(points, spacing_mi)
        # Points scale with 1/spacing^2 (area) or 1/spacing (narrow corridor); overshoot a bit.
        spacing_mi *= max(1.1, math.sqrt(len(points) / max_points) * 1.05)


def heatmap(
    routes: Sequence[Sequence[LngLat]],
    start_at: datetime,
    load_lbs: float,
    score_gusts: bool,
    weather: WeatherClient,
) -> dict:
    """Levels per point per hour (0-4, or -1 outside the forecast) plus the raw values."""
    corridor = corridor_grid(routes)
    start_h = floor_hour(start_at)
    series = weather.hourly(corridor.points, start_h, start_h + HOURS * HOUR)

    levels, wind, gust, rain, snow = [], [], [], [], []
    for s in series:
        row_l, row_w, row_g, row_r, row_s = [], [], [], [], []
        for h in range(HOURS + 1):
            t = start_h + h * HOUR
            wi = instant_index(t, s.first_hour, len(s))
            pi = accumulated_index(t, s.first_hour, len(s))
            if wi is None or pi is None:
                row_l.append(NO_DATA)
                row_w.append(0)
                row_g.append(0)
                row_r.append(0.0)
                row_s.append(0.0)
                continue
            a = classify(s.wind_mph[wi], s.rain_in[pi], s.snow_in[pi], load_lbs,
                         gust_mph=s.gust_mph[wi], score_gusts=score_gusts)  # fmt: skip
            row_l.append(int(a.level))
            row_w.append(round(s.wind_mph[wi]))
            row_g.append(round(s.gust_mph[wi]))
            row_r.append(round(s.rain_in[pi], 2))
            row_s.append(round(s.snow_in[pi], 2))
        levels.append(row_l)
        wind.append(row_w)
        gust.append(row_g)
        rain.append(row_r)
        snow.append(row_s)

    return {
        "start_at": start_h.isoformat(),
        "hours": HOURS,
        "spacing_mi": round(corridor.spacing_mi, 1),
        "points": [list(p) for p in corridor.points],
        "levels": levels,
        "wind_mph": wind,
        "gust_mph": gust,
        "rain_in_hr": rain,
        "snow_in_hr": snow,
    }
