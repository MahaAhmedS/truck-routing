from datetime import UTC, datetime

import httpx
import pytest

from trips.providers.errors import (
    NoRouteFound,
    ProviderAuthError,
    ProviderError,
    ProviderNotConfigured,
    ProviderRateLimited,
    ProviderUnavailable,
    RouteTooComplex,
)
from trips.providers.open_meteo import HOURLY_VARIABLES, OpenMeteoClient
from trips.providers.tomtom import METERS_PER_MILE, TomTomClient, ViaArea
from trips.providers.types import Coordinate, Place

ORIGIN = Coordinate(41.0, -87.0)
DESTINATION = Coordinate(39.0, -104.0)
SECRET = "secret-key"
START = datetime(2026, 12, 31, 6, tzinfo=UTC)


def transport(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def replying(status: int = 200, json=None) -> httpx.Client:
    return transport(lambda request: httpx.Response(status, json=json))


def tomtom(client: httpx.Client) -> TomTomClient:
    return TomTomClient(SECRET, "https://tomtom.test", client)


def meteo(client: httpx.Client) -> OpenMeteoClient:
    return OpenMeteoClient("https://meteo.test", client)


def get_routes(client: httpx.Client, **options):
    return tomtom(client).truck_routes(
        ORIGIN, DESTINATION, gross_weight_kg=30_000, max_speed_mph=65, depart_at=START, **options
    )


def route_payload(progress=True) -> dict:
    points = [{"latitude": 40.0, "longitude": -100 + i / 10} for i in range(5)]
    points[2]["latitude"] = 40.05
    mile = METERS_PER_MILE
    route = {
        "summary": {"lengthInMeters": 24 * mile, "travelTimeInSeconds": 2400},
        "legs": [{"points": points}],
    }
    if progress:
        # The first half is driven much more slowly than the second.
        route["progress"] = [
            {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
            {"pointIndex": 2, "distanceInMeters": 12 * mile, "travelTimeInSeconds": 1800},
            {"pointIndex": 4, "distanceInMeters": 24 * mile, "travelTimeInSeconds": 2400},
        ]
    return {"routes": [route]}


def test_truck_request_parameters():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["params"] = request.url.params
        return httpx.Response(200, json=route_payload())

    get_routes(transport(handler), max_alternatives=2, via=ViaArea(Coordinate(42, -95), 10))

    assert "41.000000,-87.000000:circle(42.000000,-95.000000,16093):39.0" in seen["path"]
    params = seen["params"]
    assert params["travelMode"] == "truck"
    assert params["vehicleWeight"] == "30000"
    assert params["vehicleMaxSpeed"] == "105"
    assert params["maxAlternatives"] == "2"
    assert params["departAt"] == "2026-12-31T06:00:00Z"
    assert params.get_list("extendedRouteRepresentation") == ["distance", "travelTime"]


def test_route_times_come_from_progress_not_average_speed():
    [track] = get_routes(replying(json=route_payload()))
    assert track.total_miles == pytest.approx(24)
    assert track.at_mile(12).second == pytest.approx(1800)
    assert track.at_mile(18).second == pytest.approx(2100)


def test_route_without_progress_still_works():
    [track] = get_routes(replying(json=route_payload(progress=False)))
    assert track.total_seconds == 2400
    assert track.at_mile(12).second == pytest.approx(1200)


def test_tomtom_needs_a_key():
    with pytest.raises(ProviderNotConfigured):
        TomTomClient("", "https://tomtom.test")


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (400, {}, ProviderError),
        (400, {"detailedError": {"code": "NO_ROUTE_FOUND"}}, NoRouteFound),
        (400, {"detailedError": {"code": "MAP_MATCHING_FAILURE"}}, NoRouteFound),
        (400, {"detailedError": {"code": "COMPUTE_TIME_LIMIT_EXCEEDED"}}, RouteTooComplex),
        (403, {}, ProviderAuthError),
        (429, {}, ProviderRateLimited),
        (503, {}, ProviderUnavailable),
    ],
)
def test_http_failures_are_translated_without_leaking_the_key(status, body, expected):
    with pytest.raises(ProviderError) as caught:
        get_routes(replying(status, body))
    assert type(caught.value) is expected
    assert SECRET not in str(caught.value)


def test_timeouts_are_translated_without_leaking_the_key():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"timed out: {request.url}")

    with pytest.raises(ProviderUnavailable) as caught:
        get_routes(transport(handler))
    assert SECRET not in str(caught.value)
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("payload", [{"nope": 1}, {"routes": [{"legs": []}]}])
def test_unexpected_tomtom_payload_is_an_error(payload):
    with pytest.raises(ProviderUnavailable):
        get_routes(replying(json=payload))


def test_place_labels_include_business_names():
    result = {
        "poi": {"name": "Truck Stop"},
        "address": {"freeformAddress": "1 Main St, Omaha, NE"},
        "position": {"lat": 41.2, "lon": -96},
    }
    places = tomtom(replying(json={"results": [result]})).search_places("truck")
    assert places == [Place("Truck Stop, 1 Main St, Omaha, NE", 41.2, -96)]


HOURLY = {
    "time": ["2026-12-31T06:00", "2026-12-31T07:00"],
    "wind_speed_10m": [10, 20],
    "wind_gusts_10m": [15, 30],
    "rain": [0.1, None],
    "showers": [0.2, 0.1],
    "snowfall": [0, 0],
}


def test_open_meteo_adds_showers_to_rain_and_keeps_gaps():
    [forecast] = meteo(replying(json={"hourly": HOURLY})).hourly_forecasts([ORIGIN], START, 1)
    assert forecast.start == START
    assert forecast.rain_in == [pytest.approx(0.3), None]


def test_open_meteo_request_parameters():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.url.params)
        return httpx.Response(200, json=[{"hourly": HOURLY}] * 2)

    assert len(meteo(transport(handler)).hourly_forecasts([ORIGIN, DESTINATION], START, 50)) == 2
    assert seen["latitude"] == "41.0,39.0"
    assert seen["wind_speed_unit"] == "mph"
    assert seen["precipitation_unit"] == "inch"
    assert seen["hourly"].split(",") == list(HOURLY_VARIABLES)
    assert (seen["start_hour"], seen["end_hour"]) == ("2026-12-31T06:00", "2027-01-02T08:00")


@pytest.mark.parametrize(
    "payload",
    [{}, {"hourly": {"time": []}}, [{"hourly": HOURLY}] * 2, {"hourly": HOURLY | {"rain": [1]}}],
    ids=["empty", "missing variables", "wrong number of locations", "uneven series"],
)
def test_open_meteo_rejects_incomplete_data(payload):
    with pytest.raises(ProviderUnavailable):
        meteo(replying(json=payload)).hourly_forecasts([ORIGIN], START, 1)
