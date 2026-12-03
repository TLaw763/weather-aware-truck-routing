import pytest

from routing.services import routing_client as rc
from routing.services.routing_client import (
    Route,
    RoutingClient,
    RoutingError,
    gross_weight_tonnes,
    parse_mapbox,
    parse_ors,
    via_candidates,
)
from routing.services.sampling import Step

ORS_FEATURE = {
    "geometry": {"coordinates": [[-97.0, 32.0], [-97.0, 32.5], [-97.0, 33.0]]},
    "properties": {
        "summary": {"distance": 69.0, "duration": 3600.0},
        "segments": [
            {
                "steps": [
                    {"way_points": [0, 1], "duration": 2000, "distance": 34, "name": "Main St"},
                    {
                        "way_points": [1, 2],
                        "duration": 1600,
                        "distance": 35,
                        "name": "N Freeway, I 35E",
                    },
                    {"way_points": [2, 2], "duration": 0, "distance": 0, "name": "-"},
                ]
            }
        ],
    },
}


def test_parse_ors():
    (route,) = parse_ors({"features": [ORS_FEATURE]})
    assert route.provider == "ors"
    assert route.distance_mi == 69.0
    assert route.duration_s == 3600.0
    assert route.steps[:2] == [Step(0, 1, 2000), Step(1, 2, 1600)]
    assert route.roads == ["I 35E"]  # highway refs preferred over street names


def test_top_roads_falls_back_to_names_and_skips_county_roads():
    assert rc._top_roads({"Main St": 5, "CR 40": 9}) == ["CR 40", "Main St"]
    assert rc._top_roads({"Main St": 5, "CR 40": 9, "US 287": 1}) == ["US 287"]


def test_parse_mapbox_uses_per_edge_durations():
    data = {
        "routes": [
            {
                "geometry": {"coordinates": [[0, 0], [0, 1], [0, 2]]},
                "distance": 160934.4,
                "duration": 7200,
                "legs": [{"annotation": {"duration": [3000, 4200]}, "summary": "I 25, US 87"}],
            }
        ]
    }
    (route,) = parse_mapbox(data)
    assert route.provider == "mapbox"
    assert route.distance_mi == pytest.approx(100)
    assert route.steps == [Step(0, 1, 3000), Step(1, 2, 4200)]
    assert route.roads == ["I 25", "US 87"]


def test_gross_weight_adds_tare_and_converts_to_tonnes():
    assert gross_weight_tonnes(45_000) == pytest.approx(80_000 / 2204.62, abs=0.05)


def test_via_candidates_are_perpendicular_and_both_sides():
    a, b = (-100.0, 30.0), (-100.0, 40.0)  # due north
    vias = via_candidates(a, b, (0.1,))
    assert len(vias) == 2
    for _lng, lat in vias:
        assert lat == pytest.approx(35.0)  # at the midpoint
    assert vias[0][0] < -100 < vias[1][0] or vias[1][0] < -100 < vias[0][0]


def _route(coords, duration, provider="ors"):
    return Route(coords, 100, duration, [Step(0, len(coords) - 1, duration)], provider)


def _line(lng, n=100):
    return [(lng, 30 + i * 0.05) for i in range(n + 1)]


def test_pick_distinct_drops_duplicates_slow_and_backtracking_routes():
    primary = _route(_line(-100), 3600)
    duplicate = _route(_line(-100.001), 3700)
    too_slow = _route(_line(-99), 3600 * 2)
    spur = _route(_line(-98) + list(reversed(_line(-98)))[1:30] + _line(-98)[71:], 3800)
    good = _route(_line(-97), 4000)
    chosen = RoutingClient._pick_distinct(primary, [duplicate, too_slow, spur, good], 3)
    assert chosen == [primary, good]


class _Recorder:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_point_not_found_is_a_user_error(monkeypatch, fake_response):
    err = fake_response({"error": {"code": 2010, "message": "no point"}}, 404)
    monkeypatch.setattr(rc.requests, "post", _Recorder([err]))
    client = RoutingClient("key", mapbox_token="token")
    with pytest.raises(RoutingError) as info:
        client._ors_directions([(0, 0), (1, 1)], 10_000)
    assert info.value.user_error


def test_falls_back_to_mapbox_when_ors_is_down(monkeypatch, fake_response):
    client = RoutingClient("key", mapbox_token="token")

    def ors_down(*args, **kwargs):
        raise RoutingError("Routing service error (HTTP 503)")

    monkeypatch.setattr(client, "_ors_options", ors_down)
    mapbox = fake_response(
        {
            "routes": [
                {
                    "geometry": {"coordinates": [[0, 0], [0, 1]]},
                    "distance": 1000,
                    "duration": 60,
                    "legs": [],
                }
            ]
        }
    )
    monkeypatch.setattr(rc.requests, "get", _Recorder([mapbox]))
    routes = client.route_options((0, 0), (0, 1), 10_000)
    assert [r.provider for r in routes] == ["mapbox"]


def test_no_fallback_for_user_errors(monkeypatch):
    client = RoutingClient("key", mapbox_token="token")

    def bad_point(*args, **kwargs):
        raise RoutingError("no road", user_error=True)

    monkeypatch.setattr(client, "_ors_options", bad_point)
    with pytest.raises(RoutingError):
        client.route_options((0, 0), (0, 1), 10_000)


def test_short_trip_uses_native_alternatives(monkeypatch, fake_response):
    features = [dict(ORS_FEATURE) for _ in range(3)]
    rec = _Recorder([fake_response({"features": features})])
    monkeypatch.setattr(rc.requests, "post", rec)
    routes = RoutingClient("key").route_options((-97.0, 32.0), (-97.0, 32.3), 10_000)
    assert len(routes) == 3
    assert len(rec.calls) == 1
    body = rec.calls[0][1]["json"]
    assert body["alternative_routes"]["target_count"] == 3
    assert body["options"]["profile_params"]["restrictions"]["weight"] == gross_weight_tonnes(
        10_000
    )


def test_geocode_errors_do_not_leak_key(monkeypatch):
    import requests

    def boom(*args, **kwargs):
        raise requests.ConnectionError("https://x?api_key=SECRET failed")

    monkeypatch.setattr(rc.requests, "get", boom)
    with pytest.raises(RoutingError) as info:
        RoutingClient("SECRET").geocode("Denver")
    assert "SECRET" not in str(info.value)
