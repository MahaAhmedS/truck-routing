from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from trips.domain.checkpoints import INTERVALS_MILES
from trips.domain.ranking import RouteTotals
from trips.domain.risk import RiskLevel
from trips.domain.track import miles_between
from trips.providers.types import Place
from trips.services.analyse_trip import Checkpoint, RouteAnalysis
from trips.services.build_heatmap import Heatmap
from trips.services.compare_departures import DepartureOption
from trips.services.geography import in_service_area, timezone_at
from trips.services.plan_trip import MAX_DAYS_AHEAD, TripRequest

MAX_LOAD_LB = 100_000
PAST_TOLERANCE = timedelta(minutes=15)
UNKNOWN = "unknown"
LEVEL_CHOICES = [*(level.name.lower() for level in RiskLevel), UNKNOWN]


def level_name(level: RiskLevel | None) -> str:
    return level.name.lower() if level else UNKNOWN


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok"])


# Requests


class PlaceQuerySerializer(serializers.Serializer):
    q = serializers.CharField(min_length=3, max_length=100)


class PlaceInputSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=200)
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, data: dict) -> dict:
        if not in_service_area(data["latitude"], data["longitude"]):
            raise serializers.ValidationError(
                {"label": "Choose a place in the contiguous United States."}
            )
        return data


class TripInputSerializer(serializers.Serializer):
    origin = PlaceInputSerializer()
    destination = PlaceInputSerializer()
    departure_local = serializers.RegexField(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$",
        help_text="Wall-clock time at the origin, such as 2026-12-31T08:00.",
        error_messages={"invalid": "Enter a date and time."},
    )
    load_weight_lb = serializers.IntegerField(
        min_value=0,
        max_value=MAX_LOAD_LB,
        error_messages={
            "min_value": "Load weight can't be negative.",
            "max_value": f"Enter {MAX_LOAD_LB:,} lb or less.",
        },
    )

    def validate(self, data: dict) -> dict:
        origin, destination = Place(**data["origin"]), Place(**data["destination"])
        apart = miles_between(
            origin.latitude, origin.longitude, destination.latitude, destination.longitude
        )
        if apart < 1:
            raise serializers.ValidationError(
                {"destination": "Choose a destination at least a mile from the origin."}
            )
        data["request"] = TripRequest(
            origin=origin,
            destination=destination,
            departure_at=self._departure(data["departure_local"], origin),
            load_weight_lb=data["load_weight_lb"],
        )
        return data

    @staticmethod
    def _departure(local: str, origin: Place) -> datetime:
        zone = ZoneInfo(timezone_at(origin.latitude, origin.longitude))
        try:
            departure = datetime.fromisoformat(local).replace(tzinfo=zone)
        except ValueError:
            raise serializers.ValidationError(
                {"departure_local": "Enter a date and time."}
            ) from None
        now = timezone.now()
        if departure < now - PAST_TOLERANCE:
            raise serializers.ValidationError(
                {"departure_local": "This time has already passed at the origin."}
            )
        if departure > now + timedelta(days=MAX_DAYS_AHEAD):
            raise serializers.ValidationError(
                {"departure_local": f"Choose a time within the next {MAX_DAYS_AHEAD} days."}
            )
        return departure.astimezone(UTC)


class AnalysisQuerySerializer(serializers.Serializer):
    interval = serializers.ChoiceField(choices=INTERVALS_MILES, default=25)


# Responses


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField()
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    timezone = serializers.SerializerMethodField()

    def get_timezone(self, place: Place) -> str:
        return timezone_at(place.latitude, place.longitude)


class TripCreatedSerializer(serializers.Serializer):
    id = serializers.UUIDField()


class StopSerializer(serializers.Serializer):
    label = serializers.CharField()
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    timezone = serializers.CharField()


class TripSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    origin = serializers.SerializerMethodField()
    destination = serializers.SerializerMethodField()
    departure_at = serializers.DateTimeField()
    load_weight_lb = serializers.IntegerField()

    @extend_schema_field(StopSerializer)
    def get_origin(self, trip) -> dict:
        return self._stop(trip, "origin")

    @extend_schema_field(StopSerializer)
    def get_destination(self, trip) -> dict:
        return self._stop(trip, "destination")

    @staticmethod
    def _stop(trip, end: str) -> dict:
        names = ("label", "latitude", "longitude", "timezone")
        return {name: getattr(trip, f"{end}_{name}") for name in names}


class RoundedField(serializers.FloatField):
    def __init__(self, digits: int, **kwargs) -> None:
        self.digits = digits
        super().__init__(**kwargs)

    def to_representation(self, value: float) -> float:
        return round(float(value), self.digits)


class CheckpointWeatherSerializer(serializers.Serializer):
    # Already rounded by the forecast, so these are exactly the values that were rated.
    wind_mph = serializers.FloatField()
    gust_mph = serializers.FloatField()
    rain_in_per_hour = serializers.FloatField()
    snow_in_per_hour = serializers.FloatField()


class CheckpointSerializer(serializers.Serializer):
    mile = RoundedField(1)
    latitude = RoundedField(5)
    longitude = RoundedField(5)
    timezone = serializers.CharField()
    eta = serializers.DateTimeField()
    level = serializers.SerializerMethodField()
    drivers = serializers.SerializerMethodField()
    raised_by_load = serializers.SerializerMethodField()
    weather = CheckpointWeatherSerializer(allow_null=True)

    @extend_schema_field(serializers.ChoiceField(choices=LEVEL_CHOICES))
    def get_level(self, checkpoint: Checkpoint) -> str:
        return level_name(checkpoint.risk.level if checkpoint.risk else None)

    def get_drivers(self, checkpoint: Checkpoint) -> list[str]:
        return list(checkpoint.risk.drivers) if checkpoint.risk else []

    def get_raised_by_load(self, checkpoint: Checkpoint) -> bool:
        return bool(checkpoint.risk and checkpoint.risk.raised_by_load)


CoordinateList = serializers.ListField(
    child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)
)


def coordinates(points) -> list[list[float]]:
    """Longitude first, as map libraries expect."""
    return [[round(p.longitude, 5), round(p.latitude, 5)] for p in points]


class RiskSegmentSerializer(serializers.Serializer):
    level = serializers.SerializerMethodField()
    coordinates = serializers.SerializerMethodField()

    @extend_schema_field(serializers.ChoiceField(choices=LEVEL_CHOICES))
    def get_level(self, segment) -> str:
        return level_name(segment.level)

    @extend_schema_field(CoordinateList)
    def get_coordinates(self, segment):
        return coordinates(segment.points)


def miles_by_level(totals: RouteTotals) -> dict[str, float]:
    miles = {level_name(level): round(totals.miles(level), 1) for level in RiskLevel}
    return miles | {UNKNOWN: round(totals.unknown_miles, 1)}


class RouteSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="position")
    name = serializers.CharField()
    distance_miles = RoundedField(1, source="track.total_miles")
    duration_seconds = RoundedField(0, source="track.total_seconds")
    arrival_at = serializers.DateTimeField()
    average_risk = RoundedField(2, source="totals.average_risk")
    miles_by_level = serializers.SerializerMethodField()
    path = serializers.SerializerMethodField()
    path_seconds = serializers.SerializerMethodField()
    risk_segments = RiskSegmentSerializer(source="segments", many=True)
    checkpoints = CheckpointSerializer(many=True)

    @extend_schema_field(serializers.DictField(child=serializers.FloatField()))
    def get_miles_by_level(self, route: RouteAnalysis) -> dict[str, float]:
        return miles_by_level(route.totals)

    @extend_schema_field(CoordinateList)
    def get_path(self, route: RouteAnalysis):
        return coordinates(route.track.points)

    def get_path_seconds(self, route: RouteAnalysis) -> list[int]:
        return [round(p.second) for p in route.track.points]


class RecommendationSerializer(serializers.Serializer):
    route_id = serializers.IntegerField(source="route_index", allow_null=True)
    ranking = serializers.ListField(child=serializers.IntegerField())
    headline = serializers.CharField()
    reason = serializers.CharField()


class AnalysisSerializer(serializers.Serializer):
    trip = TripSerializer()
    interval_miles = serializers.IntegerField()
    generated_at = serializers.DateTimeField()
    recommendation = RecommendationSerializer()
    routes = RouteSerializer(many=True)


class DepartureOptionSerializer(serializers.Serializer):
    wait_hours = serializers.IntegerField()
    departure_at = serializers.DateTimeField()
    arrival_at = serializers.DateTimeField()
    is_safe = serializers.BooleanField(help_text="False when every route has No Travel miles.")
    route_id = serializers.IntegerField(help_text="The best route when leaving at this time.")
    route_name = serializers.CharField()
    miles_by_level = serializers.SerializerMethodField()

    @extend_schema_field(serializers.DictField(child=serializers.FloatField()))
    def get_miles_by_level(self, option: DepartureOption) -> dict[str, float]:
        return miles_by_level(option.totals)


class DepartureComparisonSerializer(serializers.Serializer):
    best_wait_hours = serializers.IntegerField(help_text="0 means leave at the planned time.")
    reason = serializers.CharField()
    options = DepartureOptionSerializer(many=True)


class HeatmapLayersSerializer(serializers.Serializer):
    risk = serializers.ListField(child=serializers.IntegerField())
    wind = serializers.ListField(child=serializers.IntegerField())
    rain = serializers.ListField(child=serializers.IntegerField())
    snow = serializers.ListField(child=serializers.IntegerField())


class HeatmapSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField()
    hours = serializers.IntegerField()
    points = serializers.SerializerMethodField()
    spacing_miles = RoundedField(1, source="corridor.spacing_miles")
    layers = HeatmapLayersSerializer(
        help_text="Severity times 50, hour by hour in the order of `points`. -1 means no data."
    )

    @extend_schema_field(CoordinateList)
    def get_points(self, heatmap: Heatmap) -> list[list[float]]:
        """Longitude first, as map libraries expect."""
        return [[lon / 10, lat / 10] for lat, lon in heatmap.corridor.points]
