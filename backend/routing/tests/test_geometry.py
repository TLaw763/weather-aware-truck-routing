import pytest

from routing.services.geometry import (
    backtrack_ratio,
    overlap,
    sample_every,
    simplify,
    slice_by_miles,
)
from routing.services.sampling import cumulative_distances


def test_simplify_drops_collinear_points_keeps_corners():
    line = [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (3, 2)]
    assert simplify(line, 0.01) == [(0, 0), (3, 0), (3, 2)]


def test_simplify_short_lines_unchanged():
    assert simplify([(0, 0), (1, 1)]) == [(0, 0), (1, 1)]


def test_slice_by_miles_interpolates_ends():
    coords = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
    cum = [0.0, 100.0, 200.0]
    piece = slice_by_miles(coords, cum, 50, 150)
    assert [lat for _, lat in piece] == pytest.approx([0.5, 1.0, 1.5])
    assert slice_by_miles(coords, cum, 150, 150) == []
    assert slice_by_miles(coords, cum, -10, 500)[0] == (0.0, 0.0)


def _line(lng0, lat0, lng1, lat1, n=200):
    return [(lng0 + (lng1 - lng0) * i / n, lat0 + (lat1 - lat0) * i / n) for i in range(n + 1)]


def _samples(coords):
    return sample_every(coords, cumulative_distances(coords))


def test_overlap_identical_and_separate_routes():
    a = _samples(_line(-100, 30, -100, 32))
    far = _samples(_line(-99, 30, -99, 32))
    assert overlap(a, a) == 1.0
    assert overlap(a, far) == 0.0


def test_overlap_is_relative_to_shorter_route():
    long = _samples(_line(-100, 30, -100, 34))
    part = _samples(_line(-100, 30, -100, 32))
    assert overlap(part, long) == pytest.approx(1.0)


def test_backtrack_detects_out_and_back_spur():
    out_and_back = _line(-100, 30, -100, 31) + _line(-100, 31, -100, 30.5)[1:]
    assert backtrack_ratio(_samples(out_and_back)) > 0.1
    assert backtrack_ratio(_samples(_line(-100, 30, -100, 31))) == 0
