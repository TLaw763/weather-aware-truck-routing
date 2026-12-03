"""Polyline helpers: simplify for display, slice by mileage, compare routes."""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence

from .sampling import LngLat, point_at_mile

# ~0.0005 deg is ~50 m: invisible at the zoom levels a whole trip is viewed at.
DISPLAY_TOLERANCE_DEG = 0.0005
# Cells of ~0.02 deg (~1.4 mi) for comparing routes.
CELL_DEG = 0.02


def simplify(coords: Sequence[LngLat], tolerance: float = DISPLAY_TOLERANCE_DEG) -> list[LngLat]:
    """Ramer-Douglas-Peucker, iterative (no recursion limit on long routes)."""
    n = len(coords)
    if n < 3:
        return list(coords)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance * tolerance
    while stack:
        s, e = stack.pop()
        ax, ay = coords[s]
        bx, by = coords[e]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        worst, worst_d2 = -1, tol2
        for i in range(s + 1, e):
            px, py = coords[i]
            t = 0.0 if seg2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
            qx, qy = ax + t * dx, ay + t * dy
            d2 = (px - qx) ** 2 + (py - qy) ** 2
            if d2 > worst_d2:
                worst, worst_d2 = i, d2
        if worst >= 0:
            keep[worst] = True
            stack.extend(((s, worst), (worst, e)))
    return [c for c, k in zip(coords, keep, strict=True) if k]


def _at(coords: Sequence[LngLat], cum_dist: Sequence[float], mile: float) -> LngLat:
    lng, lat, _ = point_at_mile(coords, cum_dist, cum_dist, mile)
    return (lng, lat)


def slice_by_miles(
    coords: Sequence[LngLat], cum_dist: Sequence[float], start: float, end: float
) -> list[LngLat]:
    """The part of the polyline between two mileages, with interpolated end points."""
    start, end = max(0.0, start), min(cum_dist[-1], end)
    if end <= start:
        return []
    i0 = bisect_right(cum_dist, start)
    i1 = bisect_left(cum_dist, end)
    return [_at(coords, cum_dist, start), *coords[i0:i1], _at(coords, cum_dist, end)]


def sample_every(
    coords: Sequence[LngLat], cum_dist: Sequence[float], step_mi: float = 1.0
) -> list[LngLat]:
    total = cum_dist[-1]
    count = int(total // step_mi) + 1
    return [_at(coords, cum_dist, k * step_mi) for k in range(count)]


def _cell(p: LngLat) -> tuple[int, int]:
    return (round(p[0] / CELL_DEG), round(p[1] / CELL_DEG))


def overlap(a: Sequence[LngLat], b: Sequence[LngLat]) -> float:
    """Share of the shorter route's samples that lie on the other route (0..1).

    Takes evenly spaced samples (see sample_every), not raw vertices.
    """
    ca, cb = [_cell(p) for p in a], [_cell(p) for p in b]
    if not ca or not cb:
        return 0.0
    set_a, set_b = set(ca), set(cb)
    shorter, other = (ca, set_b) if len(ca) <= len(cb) else (cb, set_a)
    return sum(1 for c in shorter if c in other) / len(shorter)


def backtrack_ratio(samples: Sequence[LngLat]) -> float:
    """Share of samples that return to a cell the route already left.

    A detour route whose via-point snapped onto a dead-end road drives in and back out;
    this catches that spur.
    """
    if len(samples) < 2:
        return 0.0
    seen: set[tuple[int, int]] = set()
    prev = None
    revisits = 0
    for p in samples:
        c = _cell(p)
        if c != prev and c in seen:
            revisits += 1
        seen.add(c)
        prev = c
    return revisits / len(samples)
