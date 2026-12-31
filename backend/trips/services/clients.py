"""One shared client per provider, so connections are reused."""

from functools import lru_cache

from django.conf import settings

from trips.providers.open_meteo import OpenMeteoClient
from trips.providers.tomtom import TomTomClient


@lru_cache(maxsize=1)
def routing_client() -> TomTomClient:
    return TomTomClient(settings.TOMTOM_API_KEY, settings.TOMTOM_BASE_URL)


@lru_cache(maxsize=1)
def weather_client() -> OpenMeteoClient:
    return OpenMeteoClient(settings.OPEN_METEO_BASE_URL)
