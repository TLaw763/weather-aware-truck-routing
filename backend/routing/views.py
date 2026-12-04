import hashlib
import json
import logging

from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .serializers import HeatmapRequestSerializer, PlanRequestSerializer
from .services.heatmap import heatmap as build_heatmap
from .services.planner import PlanError, plan_trip
from .services.routing_client import RoutingClient, RoutingError
from .services.weather_client import WeatherClient, WeatherError

log = logging.getLogger(__name__)

PLAN_CACHE_TTL_S = 10 * 60
HEATMAP_CACHE_TTL_S = 10 * 60
GEOCODE_CACHE_TTL_S = 24 * 60 * 60


class PlanThrottle(AnonRateThrottle):
    scope = "plan"


class HeatmapThrottle(AnonRateThrottle):
    scope = "heatmap"


class GeocodeThrottle(AnonRateThrottle):
    scope = "geocode"


def get_routing_client() -> RoutingClient:
    return RoutingClient(settings.ORS_API_KEY, settings.MAPBOX_TOKEN)


def get_weather_client() -> WeatherClient:
    return WeatherClient(cache=cache)


def _error(message: str, code: int) -> Response:
    return Response({"detail": message}, status=code)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
@throttle_classes([GeocodeThrottle])
def geocode(request):
    q = request.query_params.get("q", "").strip()
    if len(q) < 3:
        return Response({"results": []})
    key = "geo:" + hashlib.sha256(q.lower().encode()).hexdigest()
    results = cache.get(key)
    if results is None:
        try:
            places = get_routing_client().geocode(q)
        except RoutingError as exc:
            return _error(str(exc), status.HTTP_502_BAD_GATEWAY)
        results = [{"label": p.label, "lng": p.lng, "lat": p.lat} for p in places]
        cache.set(key, results, GEOCODE_CACHE_TTL_S)
    return Response({"results": results})


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan(request):
    serializer = PlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    req = serializer.to_plan_request()

    # Same trip, same departure minute -> same answer for a few minutes (saves API quota).
    fingerprint = json.dumps(
        {**serializer.data, "departure_at": req.departure_at.strftime("%Y-%m-%dT%H:%M%z")},
        sort_keys=True,
    )
    key = "plan:" + hashlib.sha256(fingerprint.encode()).hexdigest()
    if (cached := cache.get(key)) is not None:
        return Response(cached)

    try:
        result = plan_trip(req, get_routing_client(), get_weather_client())
    except PlanError as exc:
        return _error(str(exc), status.HTTP_422_UNPROCESSABLE_ENTITY)
    except RoutingError as exc:
        code = (
            status.HTTP_422_UNPROCESSABLE_ENTITY if exc.user_error else status.HTTP_502_BAD_GATEWAY
        )
        return _error(str(exc), code)
    except WeatherError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY)

    cache.set(key, result, PLAN_CACHE_TTL_S)
    return Response(result)


@api_view(["POST"])
@throttle_classes([HeatmapThrottle])
def heatmap(request):
    serializer = HeatmapRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    d = serializer.validated_data

    fingerprint = json.dumps(
        {**serializer.data, "start_at": d["start_at"].strftime("%Y-%m-%dT%H%z")}, sort_keys=True
    )
    key = "heat:" + hashlib.sha256(fingerprint.encode()).hexdigest()
    if (cached := cache.get(key)) is not None:
        return Response(cached)

    try:
        result = build_heatmap(
            d["routes"], d["start_at"], d["load_lbs"], d["score_gusts"], get_weather_client()
        )
    except WeatherError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY)

    cache.set(key, result, HEATMAP_CACHE_TTL_S)
    return Response(result)
