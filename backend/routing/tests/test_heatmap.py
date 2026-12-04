from datetime import UTC, datetime, timedelta

import pytest
from django.test import Client

from routing import views
from routing.services.heatmap import HOURS, NO_DATA, corridor_grid, heatmap
from routing.services.sampling import haversine_mi
from routing.services.weather_client import HourlySeries, WeatherError

START = datetime(2026, 12, 4, 14, 0, tzinfo=UTC)
# Dallas -> Oklahoma City -> Wichita (~350 mi), and a short east-west route
LONG = [(-96.80, 32.78), (-97.52, 35.47), (-97.34, 37.69)]
SHORT = [(-97.0, 33.0), (-96.0, 33.0)]


def _dist_to_route(p, route):
    # route samples are dense enough after corridor_grid's own sampling; approximate here
    best = float("inf")
    for (x0, y0), (x1, y1) in zip(route, route[1:], strict=False):
        for k in range(101):
            f = k / 100
            best = min(best, haversine_mi(p, (x0 + f * (x1 - x0), y0 + f * (y1 - y0))))
    return best


def test_corridor_points_stay_near_the_route():
    c = corridor_grid([LONG], spacing_mi=20, buffer_mi=30)
    assert c.points
    assert all(_dist_to_route(p, LONG) <= 30.5 for p in c.points)


def test_corridor_is_not_a_rectangle():
    # A diagonal route: the bounding-box corners are far from it and must be dropped.
    diag = [(-100.0, 30.0), (-94.0, 36.0)]
    c = corridor_grid([diag], spacing_mi=20, buffer_mi=30)
    assert (-100.0, 36.0) not in c.points
    assert all(_dist_to_route(p, diag) <= 30.5 for p in c.points)


def test_corridor_grows_spacing_to_respect_cap():
    c = corridor_grid([LONG], spacing_mi=5, buffer_mi=30, max_points=100)
    assert len(c.points) <= 100
    assert c.spacing_mi > 5


def test_corridor_merges_routes_without_duplicates():
    c = corridor_grid([LONG, LONG, SHORT], spacing_mi=20)
    assert len(c.points) == len(set(c.points))


class FakeWeather:
    """Calm everywhere except snow 2.5 in/hr (Severe) during the 03:00-04:00 hour."""

    def __init__(self, first_hour=START, n=HOURS + 2):
        self.first_hour, self.n = first_hour, n
        self.requested = None

    def hourly(self, points, start, end):
        self.requested = (len(points), start, end)
        snow = [0.0] * self.n
        snow[4] = 2.5  # stamped 04:00 = total for 03:00-04:00 -> slider hour +3
        wind = [10.0] * self.n
        return [HourlySeries(self.first_hour, wind, wind, [0.0] * self.n, snow) for _ in points]


def test_heatmap_shape_and_hour_alignment():
    w = FakeWeather()
    res = heatmap([SHORT], START + timedelta(minutes=20), 30_000, False, w)
    n = len(res["points"])
    assert w.requested == (n, START, START + timedelta(hours=HOURS))
    assert res["start_at"] == START.isoformat()
    assert len(res["levels"]) == n and all(len(row) == HOURS + 1 for row in res["levels"])
    row = res["levels"][0]
    assert row[3] == 3  # Severe
    assert row[2] == 0 and row[4] == 0
    assert res["snow_in_hr"][0][3] == 2.5
    assert len(res["wind_mph"][0]) == HOURS + 1


def test_heatmap_marks_hours_outside_forecast():
    res = heatmap([SHORT], START, 0, False, FakeWeather(n=10))
    row = res["levels"][0]
    assert row[8] != NO_DATA
    assert row[9] == NO_DATA and row[HOURS] == NO_DATA


def test_heatmap_uses_load_and_gusts():
    class Windy(FakeWeather):
        def hourly(self, points, start, end):
            n = self.n
            return [HourlySeries(START, [30.0] * n, [48.0] * n, [0.0] * n, [0.0] * n)
                    for _ in points]  # fmt: skip

    assert heatmap([SHORT], START, 20_000, False, Windy())["levels"][0][0] == 1  # Moderate
    assert heatmap([SHORT], START, 20_000, True, Windy())["levels"][0][0] == 3  # Severe (gusts)
    assert heatmap([SHORT], START, 35_000, True, Windy())["levels"][0][0] == 4  # + heavy load


# --- endpoint ---


def body(**overrides):
    base = {
        "routes": [[list(p) for p in LONG]],
        "start_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "load_lbs": 30_000,
        "score_gusts": True,
    }
    return {**base, **overrides}


def post(data):
    return Client().post("/api/trips/heatmap", data, content_type="application/json")


@pytest.fixture
def stub_heatmap(monkeypatch):
    calls = []

    def fake(routes, start_at, load_lbs, score_gusts, weather):
        calls.append((routes, load_lbs, score_gusts))
        return {"points": [], "levels": []}

    monkeypatch.setattr(views, "build_heatmap", fake)
    return calls


def test_heatmap_endpoint_success_and_cache(stub_heatmap):
    res = post(body())
    assert res.status_code == 200
    routes, load, gusts = stub_heatmap[0]
    assert routes[0][0] == LONG[0] and load == 30_000 and gusts is True
    post(body())
    assert len(stub_heatmap) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"routes": []},
        {"routes": [[[-96.8, 32.7]]]},  # one point
        {"routes": [[[200, 0], [0, 0]]]},
        {"routes": [[[1, 2, 3], [0, 0]]]},
        {"routes": [[list(p) for p in LONG]] * 4},
        {"load_lbs": -5},
        {"start_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
        {"start_at": (datetime.now(UTC) + timedelta(days=20)).isoformat()},
    ],
)
def test_heatmap_endpoint_validation(stub_heatmap, overrides):
    assert post(body(**overrides)).status_code == 400
    assert stub_heatmap == []


def test_heatmap_endpoint_weather_error(monkeypatch):
    def boom(*args):
        raise WeatherError("Weather service is unreachable.")

    monkeypatch.setattr(views, "build_heatmap", boom)
    res = post(body())
    assert res.status_code == 502
    assert "unreachable" in res.json()["detail"]


def test_default_cap_bounds_weather_calls():
    # Chicago -> Seattle sized corridor stays within one area forecast's call budget.
    route = [
        (-87.6, 41.9),
        (-93.3, 45.0),
        (-100.8, 46.8),
        (-108.5, 45.8),
        (-117.4, 47.7),
        (-122.3, 47.6),
    ]
    assert len(corridor_grid([route]).points) <= 180
