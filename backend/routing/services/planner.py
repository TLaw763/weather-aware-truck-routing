"""Trip planning: routes -> checkpoints -> weather at ETA -> risk -> recommendation.

Returns a JSON-ready dict; the API view only validates input and handles errors.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .forecast import accumulated_index, instant_index
from .geometry import simplify, slice_by_miles
from .recommend import Recommendation, RouteSummary, recommend, summarize
from .risk import Assessment, Risk, classify
from .routing_client import Place, Route, RoutingClient
from .sampling import Checkpoint, cumulative_distances, cumulative_times, sample_checkpoints
from .weather_client import FORECAST_DAYS, HourlySeries, WeatherClient

ROUTE_NAMES = "ABCDE"
MAX_PAST_DEPARTURE = timedelta(hours=1)
# Open-Meteo forecasts 16 days ahead; keep a few hours' margin for the last checkpoint.
FORECAST_LIMIT = timedelta(days=FORECAST_DAYS) - timedelta(hours=3)


class PlanError(Exception):
    """A request that can't be planned (shown to the user)."""


@dataclass(frozen=True, slots=True)
class PlanRequest:
    origin: Place
    destination: Place
    departure_at: datetime
    load_lbs: float
    interval_mi: int
    score_gusts: bool = False


@dataclass(slots=True)
class _ScoredRoute:
    route_id: str
    route: Route
    cum_dist: list[float]
    checkpoints: list[Checkpoint]
    assessments: list[Assessment]
    weather: list[tuple[float, float, float, float]]  # wind, gust, rain, snow at each ETA
    summary: RouteSummary


def _weather_at(series: HourlySeries, eta: datetime) -> tuple[float, float, float, float]:
    i = instant_index(eta, series.first_hour, len(series))
    j = accumulated_index(eta, series.first_hour, len(series))
    if i is None or j is None:
        raise PlanError("Part of this trip falls outside the weather forecast window.")
    return series.wind_mph[i], series.gust_mph[i], series.rain_in[j], series.snow_in[j]


def plan_trip(
    req: PlanRequest,
    routing: RoutingClient,
    weather: WeatherClient,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(UTC)
    departure = req.departure_at.astimezone(UTC).replace(microsecond=0)
    if departure < now - MAX_PAST_DEPARTURE:
        raise PlanError("Departure time is in the past.")
    if departure > now + FORECAST_LIMIT:
        raise PlanError(f"Departure must be within {FORECAST_DAYS - 1} days (forecast range).")

    origin = (req.origin.lng, req.origin.lat)
    destination = (req.destination.lng, req.destination.lat)
    routes = routing.route_options(origin, destination, req.load_lbs)

    prepared = []
    for route in routes:
        cum_dist = cumulative_distances(route.coords, total_mi=route.distance_mi)
        cum_time = cumulative_times(cum_dist, route.steps)
        prepared.append(
            (route, cum_dist, sample_checkpoints(route.coords, cum_dist, cum_time, req.interval_mi))
        )

    last_arrival = departure + timedelta(seconds=max(r.duration_s for r in routes))
    if last_arrival > now + FORECAST_LIMIT:
        raise PlanError(
            "This trip ends beyond the weather forecast range. Pick an earlier departure."
        )

    all_points = [(cp.lng, cp.lat) for _, _, cps in prepared for cp in cps]
    series = iter(weather.hourly(all_points, departure, last_arrival))

    scored = []
    for idx, (route, cum_dist, cps) in enumerate(prepared):
        route_id = ROUTE_NAMES[idx]
        assessments, wx = [], []
        for cp in cps:
            values = _weather_at(next(series), departure + timedelta(seconds=cp.elapsed_s))
            wind, gust, rain, snow = values
            wx.append(values)
            assessments.append(
                classify(wind, rain, snow, req.load_lbs, gust_mph=gust, score_gusts=req.score_gusts)
            )
        summary = summarize(
            route_id,
            route.distance_mi,
            route.duration_s,
            [(a.level, cp.segment_mi) for a, cp in zip(assessments, cps, strict=True)],
            name=f"Route {route_id}",
        )
        scored.append(_ScoredRoute(route_id, route, cum_dist, cps, assessments, wx, summary))

    rec = recommend([s.summary for s in scored])
    return _response(req, departure, scored, rec)


# --- response ------------------------------------------------------------------------------


def _r(x: float, nd: int = 2) -> float:
    return round(x, nd)


def _coords(coords) -> list[list[float]]:
    return [[round(lng, 5), round(lat, 5)] for lng, lat in coords]


def _route_json(s: _ScoredRoute, departure: datetime, rank: int, recommended: bool) -> dict:
    route, summary = s.route, s.summary
    checkpoints = []
    for cp, a, (wind, gust, rain, snow) in zip(
        s.checkpoints, s.assessments, s.weather, strict=True
    ):
        checkpoints.append(
            {
                "lng": round(cp.lng, 5),
                "lat": round(cp.lat, 5),
                "mile": _r(cp.mile, 1),
                "eta": (departure + timedelta(seconds=round(cp.elapsed_s))).isoformat(),
                "wind_mph": _r(wind, 1),
                "gust_mph": _r(gust, 1),
                "rain_in_hr": _r(rain, 3),
                "snow_in_hr": _r(snow, 3),
                "level": a.level.name,
                "driver": a.driver,
                "wind_basis": a.wind_basis,
            }
        )

    # Each checkpoint's stretch of road (midpoint to midpoint), coloured by its level on the map.
    # These are the same stretches that segment_mi counts, so map colours match the miles.
    miles = [cp.mile for cp in s.checkpoints]
    bounds = (
        [0.0] + [(a + b) / 2 for a, b in zip(miles, miles[1:], strict=False)] + [s.cum_dist[-1]]
    )
    pieces = []
    for k, a in enumerate(s.assessments):
        piece = slice_by_miles(route.coords, s.cum_dist, bounds[k], bounds[k + 1])
        if len(piece) >= 2:
            pieces.append({"level": a.level.name, "coords": _coords(simplify(piece))})

    return {
        "id": s.route_id,
        "name": summary.name,
        "rank": rank,
        "recommended": recommended,
        "provider": route.provider,
        "truck_profile": route.provider == "ors",
        "roads": route.roads,
        "distance_mi": _r(route.distance_mi, 1),
        "duration_s": round(route.duration_s),
        "arrival_at": (departure + timedelta(seconds=round(route.duration_s))).isoformat(),
        "geometry": _coords(simplify(route.coords)),
        "segments": pieces,
        "checkpoints": checkpoints,
        "miles_by_level": {lvl.name: _r(mi, 1) for lvl, mi in summary.miles_by_level.items()},
        "avg_risk": _r(summary.avg_risk),
        "max_level": summary.max_level.name,
        "blocked": summary.blocked,
    }


def _response(
    req: PlanRequest, departure: datetime, scored: list[_ScoredRoute], rec: Recommendation
) -> dict:
    rank = {rid: i + 1 for i, rid in enumerate(rec.ranking)}
    return {
        "departure_at": departure.isoformat(),
        "load_lbs": req.load_lbs,
        "interval_mi": req.interval_mi,
        "score_gusts": req.score_gusts,
        "origin": {"label": req.origin.label, "lng": req.origin.lng, "lat": req.origin.lat},
        "destination": {
            "label": req.destination.label,
            "lng": req.destination.lng,
            "lat": req.destination.lat,
        },
        "risk_levels": [lvl.name for lvl in Risk],
        "routes": [
            _route_json(s, departure, rank[s.route_id], s.route_id == rec.recommended_id)
            for s in scored
        ],
        "recommended_id": rec.recommended_id,
        "ranking": rec.ranking,
        "reason": rec.reason,
        "warnings": rec.warnings,
    }
