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
