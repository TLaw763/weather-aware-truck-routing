import pytest

from routing.services.sampling import (
    Step,
    checkpoint_miles,
    cumulative_distances,
    cumulative_times,
    haversine_mi,
    point_at_mile,
    sample_checkpoints,
)

# One degree of latitude is ~69.09 mi; points due north of each other keep the maths simple.
DEG_LAT_MI = haversine_mi((0, 0), (0, 1))


def north_line(n_degrees: int) -> list[tuple[float, float]]:
    return [(-100.0, 30.0 + i) for i in range(n_degrees + 1)]


def test_haversine_known_distance():
    # Dallas -> Denver straight line is about 663 mi
    assert haversine_mi((-96.797, 32.7767), (-104.9903, 39.7392)) == pytest.approx(663, abs=3)
    assert DEG_LAT_MI == pytest.approx(69.09, abs=0.05)


def test_cumulative_distances_scales_to_provider_total():
    coords = north_line(2)
    raw = cumulative_distances(coords)
    assert raw == pytest.approx([0, DEG_LAT_MI, 2 * DEG_LAT_MI], rel=1e-3)
    scaled = cumulative_distances(coords, total_mi=150)
    assert scaled[-1] == pytest.approx(150)
    assert scaled[1] == pytest.approx(75)


def test_cumulative_distances_needs_two_points():
    with pytest.raises(ValueError):
        cumulative_distances([(0, 0)])


def test_cumulative_times_follow_step_speeds():
    # 4 vertices, equal spacing; first step is slow (2 h for 2 edges), second fast (1 h for 1)
    cum_dist = [0, 10, 20, 30]
    steps = [Step(0, 2, 7200), Step(2, 3, 3600), Step(3, 3, 0)]
    assert cumulative_times(cum_dist, steps) == pytest.approx([0, 3600, 7200, 10800])


def test_cumulative_times_never_go_backwards_on_gaps():
    cum_dist = [0, 10, 20, 30]
    steps = [Step(0, 1, 600), Step(2, 3, 600)]  # vertex 2 not covered
    times = cumulative_times(cum_dist, steps)
    assert times == sorted(times)


@pytest.mark.parametrize(
    ("total", "interval", "expected"),
    [
        (60, 25, [0, 25, 50, 60]),
        (50, 25, [0, 25, 50]),
        (9, 10, [0, 9]),
        (120, 50, [0, 50, 100, 120]),
    ],
)
def test_checkpoint_miles(total, interval, expected):
    assert checkpoint_miles(total, interval) == pytest.approx(expected)


def test_checkpoint_miles_rejects_bad_interval():
    with pytest.raises(ValueError):
        checkpoint_miles(100, 0)


def test_point_at_mile_interpolates_position_and_time():
    coords = [(0.0, 0.0), (0.0, 1.0)]
    cum_dist = [0.0, 100.0]
    cum_time = [0.0, 7200.0]
    lng, lat, t = point_at_mile(coords, cum_dist, cum_time, 25)
    assert (lng, lat, t) == pytest.approx((0.0, 0.25, 1800.0))
    assert point_at_mile(coords, cum_dist, cum_time, -5) == (0.0, 0.0, 0.0)
    assert point_at_mile(coords, cum_dist, cum_time, 500) == (0.0, 1.0, 7200.0)


def test_sample_checkpoints_cover_whole_route():
    coords = north_line(2)
    cum_dist = cumulative_distances(coords, total_mi=60)
    cum_time = cumulative_times(cum_dist, [Step(0, 2, 3600)])  # 60 mph throughout
    cps = sample_checkpoints(coords, cum_dist, cum_time, 25)

    assert [c.mile for c in cps] == pytest.approx([0, 25, 50, 60])
    assert [c.elapsed_s for c in cps] == pytest.approx([0, 1500, 3000, 3600])
    # each checkpoint stands for half the gap on each side; together they cover the route
    assert [c.segment_mi for c in cps] == pytest.approx([12.5, 25, 17.5, 5])
    assert sum(c.segment_mi for c in cps) == pytest.approx(60)
    assert (cps[0].lng, cps[0].lat) == coords[0]
    assert (cps[-1].lng, cps[-1].lat) == pytest.approx(coords[-1])
