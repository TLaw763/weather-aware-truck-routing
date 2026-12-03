import pytest

from routing.services.risk import (
    Risk,
    classify,
    load_adjusted_wind_level,
    rain_level,
    snow_level,
    wind_level,
)

L, M, H, S, NT = Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL


@pytest.mark.parametrize(
    ("mph", "level"),
    [
        (0, L), (24.9, L),
        (25, M), (34, M), (34.9, M),
        (35, H), (44.9, H),
        (45, S), (54.9, S),
        (55, NT), (80, NT),
    ],
)  # fmt: skip
def test_wind_thresholds(mph, level):
    assert wind_level(mph) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, L), (0.099, L),
        (0.10, M), (0.249, M),
        (0.25, H), (0.499, H),
        (0.50, S), (1.00, S),
        (1.001, NT), (3, NT),
    ],
)  # fmt: skip
def test_rain_thresholds(inches, level):
    assert rain_level(inches) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, L), (0.49, L),
        (0.5, M), (0.99, M),
        (1.0, H), (1.99, H),
        (2.0, S), (3.0, S),
        (3.01, NT),
    ],
)  # fmt: skip
def test_snow_thresholds(inches, level):
    assert snow_level(inches) == level


@pytest.mark.parametrize(
    ("mph", "load", "level"),
    [
        # >=55 mph is No Travel for any load
        (55, 0, NT),
        (60, 10_000, NT),
        # 45-54 mph: No Travel only above 30,000 lb
        (45, 30_000, S),
        (45, 30_001, NT),
        (54.9, 45_000, NT),
        # 35-44 mph: Severe only above 40,000 lb
        (35, 40_000, H),
        (35, 40_001, S),
        (44.9, 80_000, S),
        # below 35 mph the load doesn't matter
        (34.9, 80_000, M),
        (10, 80_000, L),
    ],
)
def test_load_rules(mph, load, level):
    assert load_adjusted_wind_level(mph, load) == level


def test_worst_factor_wins():
    a = classify(wind_mph=10, rain_in_hr=0.3, snow_in_hr=0.6, load_lbs=20_000)
    assert a.level == H
    assert a.driver == "rain"
    assert (a.wind, a.rain, a.snow) == (L, H, M)


def test_snow_driver():
    a = classify(wind_mph=26, rain_in_hr=0, snow_in_hr=2.5, load_lbs=0)
    assert (a.level, a.driver) == (S, "snow")


def test_load_driver_when_load_raises_level():
    a = classify(wind_mph=40, rain_in_hr=0, snow_in_hr=0, load_lbs=42_000)
    assert (a.level, a.driver) == (S, "load")


def test_wind_driver_when_weather_alone_reaches_level():
    # load raises wind to Severe, but snow is already Severe on its own
    a = classify(wind_mph=40, rain_in_hr=0, snow_in_hr=2.5, load_lbs=42_000)
    assert (a.level, a.driver) == (S, "wind")


def test_calm_weather_is_low():
    a = classify(wind_mph=5, rain_in_hr=0, snow_in_hr=0, load_lbs=80_000)
    assert (a.level, a.driver) == (L, "wind")


# --- gusts -----------------------------------------------------------------------------------


def test_gusts_ignored_by_default():
    a = classify(wind_mph=20, rain_in_hr=0, snow_in_hr=0, load_lbs=0, gust_mph=50)
    assert (a.level, a.driver, a.wind_basis, a.scored_wind_mph) == (L, "wind", "sustained", 20)


def test_gusts_scored_when_enabled():
    a = classify(wind_mph=20, rain_in_hr=0, snow_in_hr=0, load_lbs=0, gust_mph=47, score_gusts=True)
    assert (a.level, a.driver, a.wind_basis, a.scored_wind_mph) == (S, "gusts", "gusts", 47)


def test_gusts_trigger_load_rules():
    # sustained 30 (Moderate), gusts 47 (Severe), heavy load -> No Travel, caused by the load
    a = classify(
        wind_mph=30, rain_in_hr=0, snow_in_hr=0, load_lbs=35_000, gust_mph=47, score_gusts=True
    )
    assert (a.level, a.driver, a.wind_basis) == (NT, "load", "gusts")


def test_gusts_at_no_travel_threshold():
    a = classify(wind_mph=35, rain_in_hr=0, snow_in_hr=0, load_lbs=0, gust_mph=55, score_gusts=True)
    assert (a.level, a.driver) == (NT, "gusts")


def test_gusts_lower_than_sustained_use_sustained():
    a = classify(wind_mph=40, rain_in_hr=0, snow_in_hr=0, load_lbs=0, gust_mph=30, score_gusts=True)
    assert (a.level, a.wind_basis, a.scored_wind_mph) == (H, "sustained", 40)


def test_gusts_in_same_band_credit_wind():
    # gusts are higher but land in the same band, so sustained wind already explains the level
    a = classify(wind_mph=36, rain_in_hr=0, snow_in_hr=0, load_lbs=0, gust_mph=42, score_gusts=True)
    assert (a.level, a.driver, a.wind_basis) == (H, "wind", "gusts")


def test_missing_gust_data_falls_back_to_sustained():
    a = classify(wind_mph=40, rain_in_hr=0, snow_in_hr=0, load_lbs=0, score_gusts=True)
    assert (a.level, a.wind_basis) == (H, "sustained")


def test_precipitation_still_wins_over_gusts():
    a = classify(
        wind_mph=10, rain_in_hr=0, snow_in_hr=3.5, load_lbs=0, gust_mph=40, score_gusts=True
    )
    assert (a.level, a.driver) == (NT, "snow")
