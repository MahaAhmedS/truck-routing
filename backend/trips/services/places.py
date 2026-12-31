import hashlib

from django.core.cache import cache

from trips.providers.types import Place

from . import clients
from .geography import in_service_area

CACHE_SECONDS = 24 * 60 * 60


def search_places(query: str) -> list[Place]:
    normalized = " ".join(query.lower().split())
    key = f"places:{hashlib.sha256(normalized.encode()).hexdigest()}"
    places = cache.get(key)
    if places is None:
        found = clients.routing_client().search_places(normalized)
        places = [p for p in found if in_service_area(p.latitude, p.longitude)]
        cache.set(key, places, CACHE_SECONDS)
    return places
