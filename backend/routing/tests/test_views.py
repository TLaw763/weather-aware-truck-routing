from datetime import UTC, datetime, timedelta

import pytest
from django.test import Client

from routing import views
from routing.services.planner import PlanError
from routing.services.routing_client import Place, RoutingError


def body(**overrides):
    base = {
        "origin": {"label": "Dallas, TX", "lng": -96.797, "lat": 32.7767},
        "destination": {"label": "Denver, CO", "lng": -104.9903, "lat": 39.7392},
        "departure_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "load_lbs": 30_000,
        "interval_mi": 25,
    }
    return {**base, **overrides}


def post(data):
    return Client().post("/api/trips/plan", data, content_type="application/json")


@pytest.fixture
def stub_plan(monkeypatch):
    calls = []

    def fake_plan(req, routing, weather):
        calls.append(req)
        return {"routes": [], "recommended_id": "A"}

    monkeypatch.setattr(views, "plan_trip", fake_plan)
    return calls


def test_plan_success_and_cache(stub_plan):
    res = post(body())
    assert res.status_code == 200
    assert res.json()["recommended_id"] == "A"
    assert stub_plan[0].score_gusts is False
    assert stub_plan[0].interval_mi == 25
    post(body())
    assert len(stub_plan) == 1  # second identical request served from cache


@pytest.mark.parametrize(
    "overrides",
    [
        {"load_lbs": -1},
        {"load_lbs": 90_000},
        {"interval_mi": 15},
        {"departure_at": "tomorrow"},
        {"origin": {"lng": 200, "lat": 0}},
        {"destination": {"label": "Dallas", "lng": -96.797, "lat": 32.7767}},  # same as origin
    ],
)
def test_plan_validation(stub_plan, overrides):
    res = post(body(**overrides))
    assert res.status_code == 400
    assert not stub_plan


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (PlanError("Departure time is in the past."), 422),
        (RoutingError("No truck route", user_error=True), 422),
        (RoutingError("Routing service is unreachable."), 502),
    ],
)
def test_plan_errors(monkeypatch, exc, code):
    def fail(*args):
        raise exc

    monkeypatch.setattr(views, "plan_trip", fail)
    res = post(body())
    assert res.status_code == code
    assert res.json()["detail"] == str(exc)


def test_geocode(monkeypatch):
    class FakeClient:
        calls = 0

        def geocode(self, q):
            FakeClient.calls += 1
            return [Place("Denver, CO, USA", -104.98, 39.74)]

    monkeypatch.setattr(views, "get_routing_client", FakeClient)
    c = Client()
    assert c.get("/api/geocode", {"q": "De"}).json() == {"results": []}
    res = c.get("/api/geocode", {"q": "Denver"})
    assert res.json()["results"][0] == {"label": "Denver, CO, USA", "lng": -104.98, "lat": 39.74}
    c.get("/api/geocode", {"q": "denver"})
    assert FakeClient.calls == 1  # cached, case-insensitive


def test_plan_is_throttled_per_client(stub_plan, settings):
    from rest_framework.settings import api_settings

    rates = {**api_settings.DEFAULT_THROTTLE_RATES, "plan": "2/hour"}
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}
    api_settings.reload()
    try:
        from routing.views import PlanThrottle

        PlanThrottle.THROTTLE_RATES = rates
        codes = [post(body(load_lbs=1000 + i)).status_code for i in range(3)]
    finally:
        settings.REST_FRAMEWORK = settings.REST_FRAMEWORK
        PlanThrottle.THROTTLE_RATES = api_settings.DEFAULT_THROTTLE_RATES
    assert codes == [200, 200, 429]
