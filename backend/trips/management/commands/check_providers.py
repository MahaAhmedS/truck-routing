from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from trips.domain.track import similarity
from trips.providers.errors import ProviderError
from trips.providers.types import Coordinate, Place
from trips.services import clients
from trips.services.plan_trip import (
    MAX_TRUCK_SPEED_MPH,
    REQUESTED_ALTERNATIVES,
    WANTED_ROUTES,
    TripRequest,
    find_routes,
)

CHICAGO = Place("Chicago, IL", 41.8781, -87.6298)
DENVER = Place("Denver, CO", 39.7392, -104.9903)


class Command(BaseCommand):
    help = "Make a few live calls to each third-party service and report whether it works."

    def handle(self, *args: Any, **options: Any) -> None:
        checks = {
            "TomTom routes": self._check_routes,
            "TomTom alternatives": self._check_alternatives,
            "TomTom search": self._check_search,
            "Open-Meteo weather": self._check_weather,
        }
        failed = []
        for name, check in checks.items():
            try:
                self.stdout.write(self.style.SUCCESS(f"[ok] {name}: {check()}"))
            except ProviderError as error:
                failed.append(name)
                self.stdout.write(self.style.ERROR(f"[failed] {name}: {error}"))
        if failed:
            raise CommandError(f"Not working: {', '.join(failed)}")

    def _check_routes(self) -> str:
        departure = timezone.now() + timedelta(hours=1)
        tracks = find_routes(
            clients.routing_client(), TripRequest(CHICAGO, DENVER, departure, 40_000)
        )
        details = ", ".join(
            f"{t.total_miles:.0f} mi in {t.total_seconds / 3600:.1f} h" for t in tracks
        )
        return f"{len(tracks)} of {WANTED_ROUTES} truck routes, Chicago to Denver ({details})"

    def _check_alternatives(self) -> str:
        """What TomTom offers by itself, before the app filters copies and adds detours."""
        first, *others = clients.routing_client().truck_routes(
            Coordinate(CHICAGO.latitude, CHICAGO.longitude),
            Coordinate(DENVER.latitude, DENVER.longitude),
            gross_weight_kg=34_000,
            max_speed_mph=MAX_TRUCK_SPEED_MPH,
            depart_at=timezone.now() + timedelta(hours=1),
            max_alternatives=REQUESTED_ALTERNATIVES,
        )
        details = ", ".join(
            f"{t.total_miles:.0f} mi, {similarity(t, first):.0%} shared" for t in others
        )
        return f"{len(others)} offered ({details})" if others else "none offered for this trip"

    def _check_search(self) -> str:
        places = clients.routing_client().search_places("Omaha")
        return f"{len(places)} suggestions for 'Omaha'"

    def _check_weather(self) -> str:
        start = timezone.now().replace(minute=0, second=0, microsecond=0)
        points = [Coordinate(p.latitude, p.longitude) for p in (CHICAGO, DENVER)]
        forecasts = clients.weather_client().hourly_forecasts(points, start, 48)
        weather = forecasts[0].at(start + timedelta(hours=1))
        if weather is None:
            return "connected, but Chicago has no data for the next hour"
        return f"{len(forecasts)} forecasts, Chicago wind {weather.wind_mph:.0f} mph"
