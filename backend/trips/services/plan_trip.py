import logging
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from trips.domain.track import Track, miles_between, similarity, worst_local_detour
from trips.models import RouteOption, Trip
from trips.providers.errors import NoRouteFound, ProviderError, RouteTooComplex
from trips.providers.tomtom import TomTomClient, ViaArea
from trips.providers.types import Coordinate, Place

from . import clients
from .geography import in_service_area, timezone_at

logger = logging.getLogger(__name__)

MAX_DAYS_AHEAD = 10
WANTED_ROUTES = 3
# TomTom's most: some are near copies and some are far slower, so there is a choice to make.
REQUESTED_ALTERNATIVES = 5
SAME_ROUTE_SIMILARITY = 0.95
# How far detours swing out, as a share of the trip. Each round is requested at once, and the wide
# round only when the narrow one was not enough.
DETOUR_ROUNDS = ((0.1,), (0.2, 0.3))
# Routes within this share of the best time are worth a driver's attention.
PRACTICAL_RATIO = 1.25
# Leaving the fastest route and rejoining it may take at most this many times as long as staying.
MAX_LOCAL_DETOUR = 2.0
# Allowed only when there would otherwise be fewer than three routes. Dead ends still fail it.
LAST_RESORT_DETOUR = 3.0

EMPTY_TRUCK_WEIGHT_LB = 35_000
KG_PER_LB = 0.45359237
MAX_TRUCK_SPEED_MPH = 65


@dataclass(frozen=True, slots=True)
class TripRequest:
    origin: Place
    destination: Place
    departure_at: datetime
    load_weight_lb: int


def plan_trip(request: TripRequest) -> Trip:
    """Find up to three distinct truck routes and save them with the trip."""
    tracks = find_routes(clients.routing_client(), request)
    now = timezone.now()
    with transaction.atomic():
        Trip.objects.filter(expires_at__lte=now).delete()
        trip = Trip.objects.create(
            origin_label=request.origin.label,
            origin_latitude=request.origin.latitude,
            origin_longitude=request.origin.longitude,
            origin_timezone=timezone_at(request.origin.latitude, request.origin.longitude),
            destination_label=request.destination.label,
            destination_latitude=request.destination.latitude,
            destination_longitude=request.destination.longitude,
            destination_timezone=timezone_at(
                request.destination.latitude, request.destination.longitude
            ),
            departure_at=request.departure_at,
            load_weight_lb=request.load_weight_lb,
        )
        RouteOption.objects.bulk_create(
            RouteOption(trip=trip, position=i, path=RouteOption.path_from(track))
            for i, track in enumerate(tracks)
        )
    return trip


def find_routes(client: TomTomClient, request: TripRequest) -> list[Track]:
    origin = Coordinate(request.origin.latitude, request.origin.longitude)
    destination = Coordinate(request.destination.latitude, request.destination.longitude)
    options = {
        "gross_weight_kg": round((request.load_weight_lb + EMPTY_TRUCK_WEIGHT_LB) * KG_PER_LB),
        # TomTom rejects times in the past, and "now" has passed by the time it reads this.
        "max_speed_mph": MAX_TRUCK_SPEED_MPH,
        "depart_at": max(request.departure_at, timezone.now() + timedelta(minutes=1)),
    }
    try:
        found = client.truck_routes(
            origin, destination, max_alternatives=REQUESTED_ALTERNATIVES, **options
        )
    except RouteTooComplex:
        found = client.truck_routes(origin, destination, **options)
    if not found:
        raise NoRouteFound("No truck route was found between these places.")

    # TomTom's own alternatives can be hundreds of miles longer. When too few are close to the
    # best time, look for others on each side of the direct line and keep the fastest.
    for offsets in DETOUR_ROUNDS:
        routes = _fastest_distinct(found)
        limit = routes[0].total_seconds * PRACTICAL_RATIO
        if len(routes) == WANTED_ROUTES and routes[-1].total_seconds <= limit:
            break
        found += _detours(client, origin, destination, offsets, options)
    routes = _fastest_distinct(found)
    return routes if len(routes) == WANTED_ROUTES else _fastest_distinct(found, LAST_RESORT_DETOUR)


def _fastest_distinct(tracks: list[Track], max_detour: float = MAX_LOCAL_DETOUR) -> list[Track]:
    """The fastest routes, without near copies of a faster one or pointless loops."""
    routes: list[Track] = []
    for track in sorted(tracks, key=lambda t: t.total_seconds):
        if len(routes) == WANTED_ROUTES:
            break
        is_new = all(similarity(track, kept) < SAME_ROUTE_SIMILARITY for kept in routes)
        if not routes or (is_new and worst_local_detour(track, routes[0]) <= max_detour):
            routes.append(track)
    return routes


def _detours(
    client: TomTomClient,
    origin: Coordinate,
    destination: Coordinate,
    offsets: tuple[float, ...],
    options: dict,
) -> list[Track]:
    """Routes through areas on each side of the direct line, requested at the same time."""

    def request(via: ViaArea) -> list[Track]:
        try:
            return client.truck_routes(origin, destination, via=via, **options)
        except ProviderError as error:
            # Two good routes beat an error page.
            logger.warning("A detour request failed: %s", error)
            return []

    areas = [area for offset in offsets for area in _detour_areas(origin, destination, offset)]
    if not areas:
        return []
    with ThreadPoolExecutor(len(areas)) as pool:
        return [track for tracks in pool.map(request, areas) for track in tracks]


def _detour_areas(origin: Coordinate, destination: Coordinate, offset: float) -> list[ViaArea]:
    """Areas either side of the middle of the trip, `offset` trip lengths away from it."""
    distance = miles_between(
        origin.latitude, origin.longitude, destination.latitude, destination.longitude
    )
    middle_latitude = (origin.latitude + destination.latitude) / 2
    middle_longitude = (origin.longitude + destination.longitude) / 2
    shrink = math.cos(math.radians(middle_latitude))
    north = destination.latitude - origin.latitude
    east = (destination.longitude - origin.longitude) * shrink

    centers = [
        Coordinate(
            middle_latitude + east * side * offset,
            middle_longitude - north * side * offset / shrink,
        )
        for side in (1, -1)
    ]
    return [
        ViaArea(center, radius_miles=max(1.0, distance * 0.04))
        for center in centers
        if in_service_area(center.latitude, center.longitude)
    ]
