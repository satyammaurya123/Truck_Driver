"""Trips endpoints, and the health check. Each view validates, calls one service and
serializes."""

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .dependencies import build_geocoder, build_trip_planner
from .serializers import (
    GeocodeQuerySerializer,
    PlaceSerializer,
    PlanTripSerializer,
    TripPlanSerializer,
)

SUGGESTION_LIMIT = 5


class PlanTripView(APIView):
    """POST /api/trips/plan: routes, checkpoint risk and a recommendation."""

    def post(self, request: Request) -> Response:
        serializer = PlanTripSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = build_trip_planner().plan(serializer.to_trip_request())
        return Response(TripPlanSerializer(plan).data)


class GeocodeView(APIView):
    """GET /api/geocode?q=Denv: up to 5 US places for the address fields."""

    def get(self, request: Request) -> Response:
        query = GeocodeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        places = build_geocoder().suggest(query.validated_data["q"], SUGGESTION_LIMIT)
        return Response({"places": PlaceSerializer(places, many=True).data})


class HealthView(APIView):
    """GET /api/health: answers as soon as the server runs, and calls no provider.

    The front end calls it when the page opens. Render's free server sleeps after 15
    minutes without requests and takes about a minute to wake, so it wakes while the
    driver types.
    """

    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})
