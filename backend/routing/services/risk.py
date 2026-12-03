"""Weather risk classification from the assessment's risk and load rules.

Thresholds (value -> level):

    Condition  Low        Moderate     High         Severe       No Travel
    Wind       <25 mph    25 to <35    35 to <45    45 to <55    >=55 mph
    Rain       <0.10 in/h 0.10 to <.25 0.25 to <.50 0.50 to 1.00 >1.00
    Snow       <0.5 in/h  0.5 to <1.0  1.0 to <2.0  2.0 to 3.0   >3.0

The brief's ranges share their edges (e.g. 0.25 is listed under Moderate and High). A value on a
shared edge goes to the higher level. The top of Severe is inclusive for rain and snow because
the No Travel column is written as ">".

Load rules raise the wind level, never lower it:
    wind >=55 mph                      -> No Travel (any load)
    wind 45-54 mph and load >30,000 lb -> No Travel
    wind 35-44 mph and load >40,000 lb -> Severe

A checkpoint's level is the worst of the wind (after load rules), rain and snow levels.

Gusts (optional, off by default): the brief only says "wind", which we read as sustained wind.
With score_gusts=True the wind used for the wind thresholds AND the load rules is the higher of
sustained wind and gusts. Gusts are what push a high-sided trailer over, so this is the stricter
reading; expect many more High/Severe/No Travel checkpoints in windy regions.
"""

from dataclasses import dataclass
from enum import IntEnum
from typing import Literal


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


Factor = Literal["wind", "gusts", "rain", "snow", "load"]
WindBasis = Literal["sustained", "gusts"]

# Wind: (exclusive upper bound, level). Anything at or above the last bound is No Travel.
WIND_BANDS_MPH = ((25.0, Risk.LOW), (35.0, Risk.MODERATE), (45.0, Risk.HIGH), (55.0, Risk.SEVERE))

# Rain/snow: (exclusive upper bound, level) for Low..High, then (inclusive upper bound) for Severe.
RAIN_BANDS_IN_HR = ((0.10, Risk.LOW), (0.25, Risk.MODERATE), (0.50, Risk.HIGH))
RAIN_SEVERE_MAX = 1.00
SNOW_BANDS_IN_HR = ((0.5, Risk.LOW), (1.0, Risk.MODERATE), (2.0, Risk.HIGH))
SNOW_SEVERE_MAX = 3.0

HEAVY_LOAD_LBS = 30_000  # 45-54 mph wind + load above this -> No Travel
VERY_HEAVY_LOAD_LBS = 40_000  # 35-44 mph wind + load above this -> Severe


def wind_level(mph: float) -> Risk:
    for upper, level in WIND_BANDS_MPH:
        if mph < upper:
            return level
    return Risk.NO_TRAVEL


def _precip_level(value: float, bands: tuple[tuple[float, Risk], ...], severe_max: float) -> Risk:
    for upper, level in bands:
        if value < upper:
            return level
    return Risk.SEVERE if value <= severe_max else Risk.NO_TRAVEL


def rain_level(in_per_hr: float) -> Risk:
    return _precip_level(in_per_hr, RAIN_BANDS_IN_HR, RAIN_SEVERE_MAX)


def snow_level(in_per_hr: float) -> Risk:
    return _precip_level(in_per_hr, SNOW_BANDS_IN_HR, SNOW_SEVERE_MAX)


def load_adjusted_wind_level(mph: float, load_lbs: float) -> Risk:
    """Wind level after the load rules. Never lower than the plain wind level."""
    level = wind_level(mph)
    if level == Risk.SEVERE and load_lbs > HEAVY_LOAD_LBS:
        return Risk.NO_TRAVEL
    if level == Risk.HIGH and load_lbs > VERY_HEAVY_LOAD_LBS:
        return Risk.SEVERE
    return level


@dataclass(frozen=True, slots=True)
class Assessment:
    level: Risk
    driver: Factor  # what set the level, for the UI ("High: wind 38 mph")
    wind: Risk  # wind level after load rules, from the wind basis below
    rain: Risk
    snow: Risk
    wind_basis: WindBasis  # which wind value was scored
    scored_wind_mph: float


def classify(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_lbs: float,
    *,
    gust_mph: float | None = None,
    score_gusts: bool = False,
) -> Assessment:
    """Risk level at one point, with the factor that determined it.

    On a tie the driver is the first of wind, snow, rain (wind is also the only factor the
    load rules change). "load" means the load rules raised the level above what the weather
    alone would give; "gusts" means gusts raised it above what sustained wind would give.
    """
    scored_mph = wind_mph
    if score_gusts and gust_mph is not None and gust_mph > wind_mph:
        scored_mph = gust_mph
    use_gusts = scored_mph != wind_mph

    wind = load_adjusted_wind_level(scored_mph, load_lbs)
    rain = rain_level(rain_in_hr)
    snow = snow_level(snow_in_hr)
    level = max(wind, rain, snow)

    driver: Factor
    if wind == level:
        if max(wind_level(scored_mph), rain, snow) < level:
            driver = "load"
        elif use_gusts and max(wind_level(wind_mph), rain, snow) < level:
            driver = "gusts"
        else:
            driver = "wind"
    elif snow == level:
        driver = "snow"
    else:
        driver = "rain"
    return Assessment(
        level=level,
        driver=driver,
        wind=wind,
        rain=rain,
        snow=snow,
        wind_basis="gusts" if use_gusts else "sustained",
        scored_wind_mph=scored_mph,
    )
