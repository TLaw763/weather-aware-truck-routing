"""Checkpoints every N miles along a route, with the truck's elapsed time at each one.

A route is a polyline of (lng, lat) vertices. We build two arrays over its vertices:
  - cumulative distance in miles (haversine, optionally scaled to the provider's total), and
  - cumulative time in seconds, spreading each routing step's duration over its vertices
    by distance, so ETAs follow the real speed of each road rather than a trip average.
Checkpoints are interpolated at 0, N, 2N, ... miles plus the destination.
"""

import math
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass

EARTH_RADIUS_MI = 3958.7613

LngLat = tuple[float, float]


def haversine_mi(a: LngLat, b: LngLat) -> float:
    lng1, lat1, lng2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


def cumulative_distances(coords: Sequence[LngLat], total_mi: float | None = None) -> list[float]:
    """Miles from the start to each vertex.

    If total_mi is given (the routing provider's distance), the result is scaled so the last
    value equals it; the provider measures road distance more precisely than the simplified
    polyline does.
    """
    if len(coords) < 2:
        raise ValueError("a route needs at least two points")
    cum = [0.0]
    for a, b in zip(coords, coords[1:], strict=False):
        cum.append(cum[-1] + haversine_mi(a, b))
    if total_mi is not None and cum[-1] > 0:
        scale = total_mi / cum[-1]
        cum = [d * scale for d in cum]
    return cum


@dataclass(frozen=True, slots=True)
class Step:
    """A routing instruction covering vertices start..end (inclusive) in duration_s seconds."""

    start: int
    end: int
    duration_s: float


def cumulative_times(cum_dist: Sequence[float], steps: Sequence[Step]) -> list[float]:
    """Seconds from the start to each vertex, spreading each step's time by distance."""
    times = [0.0] * len(cum_dist)
    elapsed = 0.0
    for step in sorted(steps, key=lambda s: s.start):
        d0 = cum_dist[step.start]
        span = cum_dist[step.end] - d0
        for i in range(step.start + 1, step.end + 1):
            frac = (cum_dist[i] - d0) / span if span > 0 else 1.0
            times[i] = elapsed + step.duration_s * frac
        elapsed += step.duration_s
    # Vertices no step covered keep the previous time, so the array never goes backwards.
    for i in range(1, len(times)):
        times[i] = max(times[i], times[i - 1])
    return times


@dataclass(frozen=True, slots=True)
class Checkpoint:
    lng: float
    lat: float
    mile: float  # distance from the start
    elapsed_s: float  # time from departure
    segment_mi: float  # road this checkpoint stands for: half the gap on each side


def point_at_mile(
    coords: Sequence[LngLat], cum_dist: Sequence[float], cum_time: Sequence[float], mile: float
) -> tuple[float, float, float]:
    """(lng, lat, elapsed_s) at a given distance along the route, linearly interpolated."""
    if mile <= 0:
        return coords[0][0], coords[0][1], cum_time[0]
    if mile >= cum_dist[-1]:
        return coords[-1][0], coords[-1][1], cum_time[-1]
    i = bisect_left(cum_dist, mile)  # first vertex at or past this mile
    d0, d1 = cum_dist[i - 1], cum_dist[i]
    f = (mile - d0) / (d1 - d0) if d1 > d0 else 0.0
    (lng0, lat0), (lng1, lat1) = coords[i - 1], coords[i]
    return (
        lng0 + f * (lng1 - lng0),
        lat0 + f * (lat1 - lat0),
        cum_time[i - 1] + f * (cum_time[i] - cum_time[i - 1]),
    )


def checkpoint_miles(total_mi: float, interval_mi: float) -> list[float]:
    """0, N, 2N, ... and the end of the route."""
    if interval_mi <= 0:
        raise ValueError("interval must be positive")
    miles = [k * interval_mi for k in range(int(total_mi // interval_mi) + 1)]
    if total_mi - miles[-1] > 1e-6:
        miles.append(total_mi)
    return miles


def sample_checkpoints(
    coords: Sequence[LngLat],
    cum_dist: Sequence[float],
    cum_time: Sequence[float],
    interval_mi: float,
) -> list[Checkpoint]:
    miles = checkpoint_miles(cum_dist[-1], interval_mi)
    last = len(miles) - 1
    checkpoints = []
    for k, mile in enumerate(miles):
        left = (mile - miles[k - 1]) / 2 if k > 0 else 0.0
        right = (miles[k + 1] - mile) / 2 if k < last else 0.0
        lng, lat, elapsed = point_at_mile(coords, cum_dist, cum_time, mile)
        checkpoints.append(Checkpoint(lng, lat, mile, elapsed, left + right))
    return checkpoints
