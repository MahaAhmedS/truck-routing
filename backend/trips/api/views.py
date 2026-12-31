from uuid import UUID

from django.http import Http404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from trips.models import Trip
from trips.services.analyse_trip import analyse_trip
from trips.services.build_heatmap import build_heatmap
from trips.services.compare_departures import compare_departures
from trips.services.places import search_places
from trips.services.plan_trip import plan_trip

from .serializers import (
    AnalysisQuerySerializer,
    AnalysisSerializer,
    DepartureComparisonSerializer,
    HealthSerializer,
    HeatmapSerializer,
    PlaceQuerySerializer,
    PlaceSerializer,
    TripCreatedSerializer,
    TripInputSerializer,
)


def get_trip(trip_id: UUID) -> Trip:
    trip = (
        Trip.objects.filter(pk=trip_id, expires_at__gt=timezone.now())
        .prefetch_related("routes")
        .first()
    )
    if trip is None:
        raise Http404
    return trip


class HealthView(APIView):
    """Reports that the API process is up. Never calls third parties, so it costs no quota."""

    @extend_schema(responses=HealthSerializer)
    def get(self, request: Request) -> Response:
        return Response(HealthSerializer({"status": "ok"}).data)


class PlacesView(APIView):
    """Suggest places for a partly typed address."""

    throttle_scope = "places"

    @extend_schema(parameters=[PlaceQuerySerializer], responses=PlaceSerializer(many=True))
    def get(self, request: Request) -> Response:
        query = PlaceQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        places = search_places(query.validated_data["q"])
        return Response(PlaceSerializer(places, many=True).data)


class TripsView(APIView):
    """Find truck routes and save them as a trip."""

    throttle_scope = "trips"

    @extend_schema(request=TripInputSerializer, responses={201: TripCreatedSerializer})
    def post(self, request: Request) -> Response:
        serializer = TripInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        trip = plan_trip(serializer.validated_data["request"])
        return Response(TripCreatedSerializer(trip).data, status=status.HTTP_201_CREATED)


class AnalysisView(APIView):
    """Checkpoints, weather risk and the recommended route."""

    throttle_scope = "analysis"

    @extend_schema(parameters=[AnalysisQuerySerializer], responses=AnalysisSerializer)
    def get(self, request: Request, trip_id: UUID) -> Response:
        query = AnalysisQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        analysis = analyse_trip(get_trip(trip_id), query.validated_data["interval"])
        return Response(AnalysisSerializer(analysis).data)


class DeparturesView(APIView):
    """Compares leaving at the planned time with leaving up to 24 hours later."""

    throttle_scope = "departures"

    @extend_schema(parameters=[AnalysisQuerySerializer], responses=DepartureComparisonSerializer)
    def get(self, request: Request, trip_id: UUID) -> Response:
        query = AnalysisQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        comparison = compare_departures(get_trip(trip_id), query.validated_data["interval"])
        return Response(DepartureComparisonSerializer(comparison).data)


class HeatmapView(APIView):
    """Weather severity around the routes for the 48 hours after departure."""

    throttle_scope = "heatmap"

    @extend_schema(responses=HeatmapSerializer)
    def get(self, request: Request, trip_id: UUID) -> Response:
        return Response(HeatmapSerializer(build_heatmap(get_trip(trip_id))).data)
