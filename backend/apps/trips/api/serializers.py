"""Request validation and response shapes for the trips API."""

from datetime import datetime
from typing import Any, ClassVar

from rest_framework import serializers

from apps.trips.domain.entities import GeoPoint
from apps.trips.domain.enums import RiskLevel
from apps.trips.domain.geo import simplify
from apps.trips.domain.heatmap import HEATMAP_HOUR_COUNT, Heatmap
from apps.trips.services.trip_planner import PlannedRoute, TripRequest

# The brief's sampling choices.
SAMPLE_INTERVALS_MILES = (10, 25, 50)
DEFAULT_SAMPLE_INTERVAL_MILES = 25
# The load rules start above 30,000 and 40,000 lb. 60,000 lb is an assumed upper limit.
MIN_LOAD_WEIGHT_LB = 1
MAX_LOAD_WEIGHT_LB = 60_000
# Points closer than this to the line are dropped for drawing. On the recorded
# Chicago-Denver route it cuts 7,609 points to 961 (Step 3a).
DISPLAY_TOLERANCE_MILES = 0.01
# What <input type="datetime-local"> sends, with or without seconds.
LOCAL_TIME_FORMATS = ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S")
COORDINATE_DECIMALS = 5  # about 1 m
# Heatmap hours carry an index into this list instead of the level's name, which keeps
# 250 cells x 49 hours small. Same order as the front end's RISK_LEVELS.
HEATMAP_LEVELS = tuple(RiskLevel)
HEATMAP_LEVEL_INDEX = {level: index for index, level in enumerate(HEATMAP_LEVELS)}


# ---- Request ----


class LocalDateTimeField(serializers.Field):
    """A wall-clock time such as 2026-12-13T06:00, without a time zone."""

    default_error_messages: ClassVar[dict[str, str]] = {
        "invalid": "Use local time in the format YYYY-MM-DDTHH:MM, without a time zone.",
    }

    def to_internal_value(self, data: Any) -> datetime:
        if isinstance(data, str):
            for time_format in LOCAL_TIME_FORMATS:
                try:
                    # No time zone on purpose: the planner applies the origin's.
                    return datetime.strptime(data, time_format)
                except ValueError:
                    continue
        self.fail("invalid")

    def to_representation(self, value: datetime) -> str:
        return value.isoformat(timespec="minutes")


class PointInputSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(max_length=200, required=False, allow_blank=True)


class PlanTripSerializer(serializers.Serializer):
    origin = PointInputSerializer()
    destination = PointInputSerializer()
    departure_local = LocalDateTimeField()
    load_weight_lb = serializers.IntegerField(
        min_value=MIN_LOAD_WEIGHT_LB, max_value=MAX_LOAD_WEIGHT_LB
    )
    sample_interval_miles = serializers.ChoiceField(
        choices=SAMPLE_INTERVALS_MILES, default=DEFAULT_SAMPLE_INTERVAL_MILES
    )

    def to_trip_request(self) -> TripRequest:
        data = self.validated_data
        return TripRequest(
            origin=GeoPoint(data["origin"]["lat"], data["origin"]["lng"]),
            destination=GeoPoint(data["destination"]["lat"], data["destination"]["lng"]),
            departure_local=data["departure_local"],
            load_weight_lb=data["load_weight_lb"],
            sample_interval_miles=data["sample_interval_miles"],
        )


class GeocodeQuerySerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=100)


# ---- Response ----


class RoundedFloatField(serializers.FloatField):
    """A float rounded for output, so responses carry no false precision."""

    def __init__(self, decimals: int, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.decimals = decimals

    def to_representation(self, value: float) -> float:
        return round(float(value), self.decimals)


class WeatherSerializer(serializers.Serializer):
    wind_mph = serializers.FloatField()
    wind_gust_mph = serializers.FloatField()
    rain_in_per_hr = serializers.FloatField()
    snow_in_per_hr = serializers.FloatField()


class CheckpointSerializer(serializers.Serializer):
    """One PlannedCheckpoint."""

    mile = RoundedFloatField(1, source="checkpoint.mile")
    lat = RoundedFloatField(COORDINATE_DECIMALS, source="checkpoint.point.lat")
    lng = RoundedFloatField(COORDINATE_DECIMALS, source="checkpoint.point.lng")
    eta_utc = serializers.DateTimeField(source="checkpoint.eta_utc")
    risk_level = serializers.CharField(source="risk.level")
    deciding_factor = serializers.CharField(source="risk.deciding_factor", allow_null=True)
    missing_factors = serializers.ListField(
        child=serializers.CharField(), source="risk.missing_factors"
    )
    weather = WeatherSerializer(allow_null=True)  # null when the forecast has no data


class RouteSerializer(serializers.Serializer):
    """One PlannedRoute."""

    id = serializers.CharField(source="summary.route_id")
    label = serializers.CharField(source="summary.label")
    distance_miles = RoundedFloatField(1, source="summary.distance_miles")
    duration_seconds = serializers.IntegerField(source="summary.duration_seconds")
    departure_utc = serializers.DateTimeField(source="route.departure_utc")
    arrival_utc = serializers.DateTimeField(source="route.arrival_utc")
    miles_by_level = serializers.SerializerMethodField()
    average_risk = RoundedFloatField(2, source="summary.average_risk", allow_null=True)
    has_no_travel = serializers.BooleanField(source="summary.has_no_travel")
    warnings = serializers.SerializerMethodField()
    geometry = serializers.SerializerMethodField()
    checkpoints = CheckpointSerializer(many=True)

    def get_miles_by_level(self, planned: PlannedRoute) -> dict[str, float]:
        return {
            level.value: round(miles, 1) for level, miles in planned.summary.miles_by_level.items()
        }

    def get_warnings(self, planned: PlannedRoute) -> list[str]:
        """Routing notices, such as a truck restriction on the way."""
        return [notice.title for notice in planned.route.notices]

    def get_geometry(self, planned: PlannedRoute) -> list[list[float]]:
        """[lng, lat] pairs, the order map libraries use (GeoJSON)."""
        return [
            [round(point.lng, COORDINATE_DECIMALS), round(point.lat, COORDINATE_DECIMALS)]
            for point in simplify(planned.route.geometry, DISPLAY_TOLERANCE_MILES)
        ]


class HeatmapSerializer(serializers.Serializer):
    """One Heatmap: per cell, one level index per hour from departure."""

    start_utc = serializers.DateTimeField()
    hour_count = serializers.SerializerMethodField()
    cell_size_deg = serializers.FloatField()
    levels = serializers.SerializerMethodField()
    cells = serializers.SerializerMethodField()

    def get_hour_count(self, _heatmap: Heatmap) -> int:
        return HEATMAP_HOUR_COUNT

    def get_levels(self, _heatmap: Heatmap) -> list[str]:
        return [level.value for level in HEATMAP_LEVELS]

    def get_cells(self, heatmap: Heatmap) -> list[dict[str, Any]]:
        # Plain dicts, not a nested serializer: 250 cells x 49 hours is the largest part
        # of the answer, and DRF fields per value would be slow.
        return [
            {
                # Centers are multiples of 0.125 degrees, exact as floats: no rounding.
                "lat": cell.center.lat,
                "lng": cell.center.lng,
                "hours": [HEATMAP_LEVEL_INDEX[level] for level in cell.levels],
            }
            for cell in heatmap.cells
        ]


class TripPlanSerializer(serializers.Serializer):
    """One TripPlan."""

    time_zone = serializers.CharField()
    departure_utc = serializers.DateTimeField()
    routes = RouteSerializer(many=True)
    recommended_route_id = serializers.CharField(
        source="recommendation.recommended_route_id", allow_null=True
    )
    recommendation_reason = serializers.CharField(source="recommendation.reason")
    ranked_route_ids = serializers.ListField(
        child=serializers.CharField(), source="recommendation.ranked_route_ids"
    )
    heatmap = HeatmapSerializer(allow_null=True)  # null when the trip is too long for it
    notes = serializers.ListField(child=serializers.CharField())


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField()
    lat = serializers.FloatField(source="point.lat")
    lng = serializers.FloatField(source="point.lng")
    # The form fills in a departure time in the origin's zone, not the browser's.
    time_zone = serializers.CharField(allow_null=True)
