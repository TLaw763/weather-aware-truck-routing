from datetime import UTC, datetime

import pytest

from routing.services import weather_client as wc
from routing.services.weather_client import WeatherClient, WeatherError, parse_location


def loc(wind, rain=0.0, showers=0.0, snow=0.0, hours=3):
    return {
        "hourly": {
            "time": [f"2026-12-03T{12 + i:02d}:00" for i in range(hours)],
            "wind_speed_10m": [wind] * hours,
            "wind_gusts_10m": [wind * 1.5] * hours,
            "rain": [rain] * hours,
            "showers": [showers] * hours,
            "snowfall": [snow] * (hours - 1) + [None],
        }
    }


def test_parse_location_sums_rain_and_showers_and_handles_nulls():
    s = parse_location(loc(10, rain=0.1, showers=0.05, snow=0.2))
    assert s.first_hour == datetime(2026, 12, 3, 12, tzinfo=UTC)
    assert s.rain_in == pytest.approx([0.15] * 3)
    assert s.snow_in == [0.2, 0.2, 0.0]
    assert s.gust_mph == [15.0] * 3
    assert len(s) == 3


class DictCache:
    def __init__(self):
        self.data = {}

    def get_many(self, keys):
        return {k: self.data[k] for k in keys if k in self.data}

    def set_many(self, data, timeout=None):
        self.data.update(data)


def test_hourly_batches_dedupes_and_caches(monkeypatch, fake_response):
    calls = []

    def fake_get(url, params, timeout):
        n = len(params["latitude"].split(","))
        calls.append(params)
        data = [loc(5 + i) for i in range(n)]
        return fake_response(data if n > 1 else data[0])

    monkeypatch.setattr(wc.requests, "get", fake_get)
    client = WeatherClient(cache=DictCache())
    start = datetime(2026, 12, 3, 12, 20, tzinfo=UTC)
    end = datetime(2026, 12, 3, 13, 40, tzinfo=UTC)
    points = [(-97.0, 32.0), (-97.001, 32.001), (-98.0, 33.0)]  # first two round together

    series = client.hourly(points, start, end)
    assert len(series) == 3
    assert series[0] is series[1]
    assert len(calls) == 1
    assert calls[0]["start_hour"] == "2026-12-03T12:00"
    assert calls[0]["end_hour"] == "2026-12-03T14:00"  # +1 h for precipitation totals
    assert calls[0]["wind_speed_unit"] == "mph"
    assert calls[0]["precipitation_unit"] == "inch"

    client.hourly(points, start, end)
    assert len(calls) == 1  # served from cache


def test_hourly_chunks_large_requests(monkeypatch, fake_response):
    sizes = []

    def fake_get(url, params, timeout):
        n = len(params["latitude"].split(","))
        sizes.append(n)
        return fake_response([loc(5) for _ in range(n)])

    monkeypatch.setattr(wc.requests, "get", fake_get)
    points = [(-100 + i * 0.1, 35.0) for i in range(120)]
    t = datetime(2026, 12, 3, 12, tzinfo=UTC)
    assert len(WeatherClient().hourly(points, t, t)) == 120
    assert sorted(sizes) == [20, 50, 50]


def test_hourly_error(monkeypatch, fake_response):
    monkeypatch.setattr(
        wc.requests, "get", lambda *a, **k: fake_response({"reason": "out of range"}, 400)
    )
    t = datetime(2026, 12, 3, 12, tzinfo=UTC)
    with pytest.raises(WeatherError, match="out of range"):
        WeatherClient().hourly([(0, 0)], t, t)


def test_hourly_rate_limited(monkeypatch, fake_response):
    monkeypatch.setattr(
        wc.requests, "get", lambda *a, **k: fake_response({"reason": "Minutely limit"}, 429)
    )
    t = datetime(2026, 12, 3, 12, tzinfo=UTC)
    with pytest.raises(WeatherError, match="busy"):
        WeatherClient().hourly([(0, 0)], t, t)
