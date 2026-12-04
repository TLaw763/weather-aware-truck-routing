from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .services.planner import PlanRequest
from .services.routing_client import Place
from .services.sampling import haversine_mi

MAX_LOAD_LBS = 80_000
MIN_TRIP_MI = 1


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    lng = serializers.FloatField(min_value=-180, max_value=180)
    lat = serializers.FloatField(min_value=-90, max_value=90)


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_at = serializers.DateTimeField()
    load_lbs = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LBS)
    interval_mi = serializers.ChoiceField(choices=[10, 25, 50])
    score_gusts = serializers.BooleanField(default=False)

    def validate(self, attrs):
        a, b = attrs["origin"], attrs["destination"]
        if haversine_mi((a["lng"], a["lat"]), (b["lng"], b["lat"])) < MIN_TRIP_MI:
            raise serializers.ValidationError("Origin and destination are the same place.")
        return attrs

    def to_plan_request(self) -> PlanRequest:
        d = self.validated_data
        return PlanRequest(
            origin=Place(**d["origin"]),
            destination=Place(**d["destination"]),
            departure_at=d["departure_at"],
            load_lbs=d["load_lbs"],
            interval_mi=int(d["interval_mi"]),
            score_gusts=d["score_gusts"],
        )


MAX_ROUTES = 3
MAX_ROUTE_POINTS = 2_000
HEATMAP_MAX_DAYS_AHEAD = 14  # +48 h must stay inside Open-Meteo's 16-day forecast


class LngLatField(serializers.ListField):
    child = serializers.FloatField()

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if len(value) != 2 or not (-180 <= value[0] <= 180 and -90 <= value[1] <= 90):
            raise serializers.ValidationError("Expected [lng, lat].")
        return (value[0], value[1])


class HeatmapRequestSerializer(serializers.Serializer):
    routes = serializers.ListField(
        child=serializers.ListField(child=LngLatField(), min_length=2, max_length=MAX_ROUTE_POINTS),
        min_length=1,
        max_length=MAX_ROUTES,
    )
    start_at = serializers.DateTimeField()
    load_lbs = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LBS)
    score_gusts = serializers.BooleanField(default=False)

    def validate_start_at(self, value):
        now = timezone.now()
        if not now - timedelta(hours=1) <= value <= now + timedelta(days=HEATMAP_MAX_DAYS_AHEAD):
            raise serializers.ValidationError(
                f"Start time must be between now and {HEATMAP_MAX_DAYS_AHEAD} days ahead."
            )
        return value
