"""Forecasts for many places at once, cached on a shared grid."""

from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from django.core.cache import cache
from django.utils import timezone

from trips.domain.departures import LONGEST_WAIT_HOURS
from trips.domain.forecast import HourlyForecast
from trips.providers.types import Coordinate

from . import clients

CACHE_SECONDS = 30 * 60
BATCH_SIZE = 50
PARALLEL_REQUESTS = 4
HEATMAP_HOURS = 48
# Short windows keep downloads small. The long one covers departures up to 10 days ahead.
WINDOW_DAYS = (4, 14)

# Latitude and longitude in tenths of a degree. Forecast models are about this coarse, and
# snapping lets nearby checkpoints, routes and the heatmap share one lookup.
Cell = tuple[int, int]


def cell_for(latitude: float, longitude: float) -> Cell:
    return round(latitude * 10), round(longitude * 10)


@dataclass(frozen=True, slots=True)
class ForecastWindow:
    """Whole days of forecast, starting at midnight UTC.

    Open-Meteo charges per place, not per hour, up to 14 days. Asking for whole days means a
    changed departure time, load or interval reuses the forecasts already fetched.
    """

    start: datetime
    days: int

    @classmethod
    def for_trip(cls, departure_at: datetime, longest_seconds: float) -> "ForecastWindow":
        first = min(departure_at, timezone.now()).astimezone(UTC)
        start = first.replace(hour=0, minute=0, second=0, microsecond=0)
        # The heatmap runs for 48 hours. A long drive that also leaves later may need more. One
        # spare hour is needed because rain and snow are reported at the end of their hour.
        needed = departure_at + max(
            timedelta(hours=HEATMAP_HOURS),
            timedelta(hours=LONGEST_WAIT_HOURS, seconds=longest_seconds),
        )
        needed += timedelta(hours=2)
        fits = (days for days in WINDOW_DAYS if start + timedelta(days=days) >= needed)
        return cls(start, next(fits, WINDOW_DAYS[-1]))


def get_forecasts(cells: Iterable[Cell], window: ForecastWindow) -> dict[Cell, HourlyForecast]:
    prefix = f"weather:{window.start:%Y%m%d}:{window.days}"
    keys = {cell: f"{prefix}:{cell[0]}:{cell[1]}" for cell in dict.fromkeys(cells)}
    cached = cache.get_many(keys.values())
    forecasts = {cell: cached[key] for cell, key in keys.items() if key in cached}

    missing = [cell for cell in keys if cell not in forecasts]
    if missing:
        client = clients.weather_client()

        def fetch(batch: list[Cell]) -> dict[Cell, HourlyForecast]:
            points = [Coordinate(lat / 10, lon / 10) for lat, lon in batch]
            found = client.hourly_forecasts(points, window.start, window.days * 24 - 1)
            result = dict(zip(batch, found, strict=True))
            # Saved per batch: if a later one hits the rate limit, a retry continues from here.
            cache.set_many({keys[cell]: f for cell, f in result.items()}, CACHE_SECONDS)
            return result

        batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
        with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
            for result in pool.map(fetch, batches):
                forecasts |= result
    return forecasts
