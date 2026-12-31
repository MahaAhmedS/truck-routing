import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

from trips.domain.track import Track, TrackPoint, miles_between, simplify

from .errors import ProviderNotConfigured, ProviderUnavailable
from .http import DEFAULT_TIMEOUT, get_json
from .types import Coordinate, Place

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344
KM_PER_MILE = 1.609344


@dataclass(frozen=True, slots=True)
class ViaArea:
    """Somewhere the route should pass near, without stopping."""

    center: Coordinate
    radius_miles: float


class TomTomClient:
    """TomTom Routing and Search APIs. https://docs.tomtom.com"""

    name = "TomTom"

    def __init__(self, api_key: str, base_url: str, client: httpx.Client | None = None) -> None:
        if not api_key:
            raise ProviderNotConfigured("TOMTOM_API_KEY is not set. Add it to backend/.env.")
        self._api_key = api_key
        self._base_url = base_url
        self._client = client or httpx.Client(timeout=DEFAULT_TIMEOUT)

    def truck_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        *,
        gross_weight_kg: int,
        max_speed_mph: int,
        depart_at: datetime,
        max_alternatives: int = 0,
        via: ViaArea | None = None,
    ) -> list[Track]:
        """Return the best truck route followed by up to `max_alternatives` others."""
        stops = [_location(origin), _location(destination)]
        if via:
            radius = round(via.radius_miles * METERS_PER_MILE)
            stops.insert(1, f"circle({_location(via.center)},{radius})")
        payload = get_json(
            self._client,
            self.name,
            f"{self._base_url}/routing/1/calculateRoute/{':'.join(stops)}/json",
            {
                "key": self._api_key,
                "travelMode": "truck",
                "vehicleCommercial": "true",
                "vehicleWeight": gross_weight_kg,
                "vehicleMaxSpeed": round(max_speed_mph * KM_PER_MILE),
                "departAt": depart_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "maxAlternatives": max_alternatives,
                "routeRepresentation": "polyline",
                "extendedRouteRepresentation": ["distance", "travelTime"],
            },
        )
        try:
            return [_parse_track(route) for route in payload["routes"]]
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderUnavailable("TomTom returned an unexpected response.") from None

    def search_places(self, query: str, limit: int = 6) -> list[Place]:
        """Suggest US addresses, cities and businesses for a partly typed query."""
        payload = get_json(
            self._client,
            self.name,
            f"{self._base_url}/search/2/search/{quote(query, safe='')}.json",
            {
                "key": self._api_key,
                "typeahead": "true",
                "countrySet": "US",
                "language": "en-US",
                "limit": limit,
                # Leave out states and counties: they are too large to be a stop.
                "entityTypeSet": "Municipality,MunicipalitySubdivision,Neighbourhood,"
                "PostalCodeArea",
            },
        )
        try:
            return [_parse_place(result) for result in payload["results"]]
        except (KeyError, TypeError):
            raise ProviderUnavailable("TomTom returned an unexpected response.") from None


def _location(point: Coordinate) -> str:
    return f"{point.latitude:.6f},{point.longitude:.6f}"


def _parse_place(result: dict[str, Any]) -> Place:
    address = result["address"]["freeformAddress"]
    name = result.get("poi", {}).get("name")
    return Place(
        label=f"{name}, {address}" if name else address,
        latitude=result["position"]["lat"],
        longitude=result["position"]["lon"],
    )


def _parse_track(route: dict[str, Any]) -> Track:
    coordinates: list[tuple[float, float]] = []
    for leg in route["legs"]:
        for point in leg["points"]:
            coordinates.append((point["latitude"], point["longitude"]))

    summary = route["summary"]
    end = (len(coordinates) - 1, summary["lengthInMeters"], summary["travelTimeInSeconds"])
    anchors = [
        (entry["pointIndex"], entry["distanceInMeters"], entry["travelTimeInSeconds"])
        for entry in route.get("progress", [])
    ]
    if not anchors:
        logger.warning("TomTom sent no progress data. ETAs fall back to the average speed.")
    if not anchors or anchors[0][0] != 0:
        anchors.insert(0, (0, 0, 0))
    if anchors[-1][0] != end[0]:
        anchors.append(end)
    return Track(simplify(_with_progress(coordinates, anchors)))


def _with_progress(
    coordinates: Sequence[tuple[float, float]], anchors: Sequence[tuple[int, float, float]]
) -> list[TrackPoint]:
    """Give every point a distance and time by interpolating between TomTom's known points."""
    points = [TrackPoint(*coordinates[0], mile=0.0, second=0.0)]
    for (i, meters_a, time_a), (j, meters_b, time_b) in zip(anchors, anchors[1:], strict=False):
        lengths = [miles_between(*coordinates[k - 1], *coordinates[k]) for k in range(i + 1, j + 1)]
        total = sum(lengths)
        travelled = 0.0
        for offset, length in enumerate(lengths, start=1):
            travelled += length
            t = travelled / total if total else offset / len(lengths)
            points.append(
                TrackPoint(
                    *coordinates[i + offset],
                    mile=(meters_a + (meters_b - meters_a) * t) / METERS_PER_MILE,
                    second=time_a + (time_b - time_a) * t,
                )
            )
    return points
