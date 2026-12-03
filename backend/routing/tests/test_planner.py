from datetime import UTC, datetime, timedelta

import pytest

from routing.services.planner import PlanError, PlanRequest, plan_trip
from routing.services.routing_client import Place, Route
from routing.services.sampling import Step
from routing.services.weather_client import HourlySeries

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
HOURS = 30


def straight(lng: float, n: int = 100) -> list[tuple[float, float]]:
    # ~69 mi per degree of latitude: 1.45 degrees north ~ 100 mi
    return [(lng, 30 + 1.45 * i / n) for i in range(n + 1)]


def make_route(lng: float, hours: float) -> Route:
    coords = straight(lng)
    return Route(coords, 100.0, hours * 3600, [Step(0, len(coords) - 1, hours * 3600)], "ors",
                 ["I 35"])  # fmt: skip


class FakeRouting:
    def __init__(self, routes):
        self.routes = routes

    def route_options(self, origin, destination, load_lbs):
        return self.routes


class FakeWeather:
    """Wind depends on longitude: anything west of -100.5 gets a storm from hour 1 on."""

    def __init__(self, storm_wind=50.0):
        self.storm_wind = storm_wind
        self.requested = None

    def hourly(self, points, start, end):
        self.requested = (len(points), start, end)
        out = []
        for lng, _lat in points:
            wind = [10.0] + [self.storm_wind if lng < -100.5 else 10.0] * (HOURS - 1)
            out.append(HourlySeries(NOW, wind, [w * 1.4 for w in wind], [0.0] * HOURS,
                                    [0.0] * HOURS))  # fmt: skip
        return out


def request(**overrides) -> PlanRequest:
    base = dict(
        origin=Place("A", -100, 30),
        destination=Place("B", -100, 31.45),
        departure_at=NOW + timedelta(minutes=10),
        load_lbs=20_000,
        interval_mi=25,
    )
    return PlanRequest(**{**base, **overrides})


def test_recommends_safer_route_over_faster_one():
    fast_stormy = make_route(-101, hours=2)
    slow_calm = make_route(-100, hours=3)
    result = plan_trip(request(), FakeRouting([fast_stormy, slow_calm]), FakeWeather(), now=NOW)

    a, b = result["routes"]
    assert a["miles_by_level"]["SEVERE"] > 0  # 50 mph wind, 20,000 lb -> Severe
    assert b["miles_by_level"]["LOW"] == 100.0
    assert result["recommended_id"] == "B"
    assert result["ranking"] == ["B", "A"]
    assert (a["rank"], b["rank"], b["recommended"]) == (2, 1, True)
    assert "fewest severe-risk miles" in result["reason"]


def test_heavy_load_turns_storm_into_no_travel():
    result = plan_trip(
        request(load_lbs=35_000), FakeRouting([make_route(-101, 2)]), FakeWeather(), now=NOW
    )
    route = result["routes"][0]
    assert route["blocked"]
    assert route["max_level"] == "NO_TRAVEL"
    assert any(c["driver"] == "load" for c in route["checkpoints"])
    assert "Every route crosses No Travel" in result["warnings"][0]


def test_gust_option_changes_score():
    weather = FakeWeather(storm_wind=30)  # sustained 30 (Moderate), gusts 42 (High)
    calm = plan_trip(request(), FakeRouting([make_route(-101, 2)]), weather, now=NOW)
    gusty = plan_trip(
        request(score_gusts=True), FakeRouting([make_route(-101, 2)]), weather, now=NOW
    )
    assert calm["routes"][0]["max_level"] == "MODERATE"
    assert gusty["routes"][0]["max_level"] == "HIGH"
    assert gusty["score_gusts"] is True


def test_checkpoints_carry_eta_and_cover_the_route():
    weather = FakeWeather()
    result = plan_trip(request(), FakeRouting([make_route(-100, 2)]), weather, now=NOW)
    route = result["routes"][0]
    cps = route["checkpoints"]
    assert [c["mile"] for c in cps] == [0, 25, 50, 75, 100]
    dep = NOW + timedelta(minutes=10)
    assert cps[2]["eta"] == (dep + timedelta(hours=1)).isoformat()  # 50 mi at 50 mph
    assert route["arrival_at"] == (dep + timedelta(hours=2)).isoformat()
    assert sum(route["miles_by_level"].values()) == pytest.approx(100)
    assert len(route["segments"]) == len(cps)
    assert weather.requested[0] == len(cps)


def test_departure_in_the_past_rejected():
    with pytest.raises(PlanError, match="past"):
        plan_trip(
            request(departure_at=NOW - timedelta(hours=2)),
            FakeRouting([make_route(-100, 2)]),
            FakeWeather(),
            now=NOW,
        )


def test_trip_beyond_forecast_rejected():
    with pytest.raises(PlanError, match="forecast"):
        plan_trip(
            request(departure_at=NOW + timedelta(days=15, hours=20)),
            FakeRouting([make_route(-100, 30)]),
            FakeWeather(),
            now=NOW,
        )


def test_eta_outside_returned_series_rejected():
    with pytest.raises(PlanError, match="forecast window"):
        plan_trip(request(), FakeRouting([make_route(-100, 40)]), FakeWeather(), now=NOW)
