import copy
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone

from trips.models import Trip

CHICAGO = {"label": "Chicago, IL", "latitude": 41.8781, "longitude": -87.6298}
DENVER = {"label": "Denver, CO", "latitude": 39.7392, "longitude": -104.9903}
NEW_YORK = {"label": "New York, NY", "latitude": 40.7128, "longitude": -74.0060}
LOS_ANGELES = {"label": "Los Angeles, CA", "latitude": 34.0522, "longitude": -118.2437}

pytestmark = pytest.mark.django_db


def local(hours=3, zone="America/Chicago") -> str:
    moment = datetime.now(ZoneInfo(zone)) + timedelta(hours=hours)
    return moment.strftime("%Y-%m-%dT%H:%M")


def post_trip(client, **changes):
    body = {
        "origin": CHICAGO,
        "destination": DENVER,
        "departure_local": local(),
        "load_weight_lb": 42_000,
    } | changes
    return client.post("/api/v1/trips", body, content_type="application/json")


def error_of(response) -> dict:
    return response.json()["error"]


def test_health_reports_ok(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_openapi_schema_is_valid(tmp_path):
    output = tmp_path / "schema.yml"
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(output))
    assert "/api/v1/trips" in output.read_text()


def test_no_missing_migrations():
    call_command("makemigrations", "--check", "--dry-run")


def test_places_are_suggested_with_time_zones_and_cached(client, providers):
    for query in ("Denver", " denver "):
        response = client.get("/api/v1/places", {"q": query})
        assert response.json() == [DENVER | {"timezone": "America/Denver"}]
    assert providers.count("/search/2/") == 1


def test_place_search_needs_three_characters(client, providers):
    assert client.get("/api/v1/places", {"q": "de"}).status_code == 400
    assert not providers.requests


def test_full_trip_analysis(client, providers):
    created = post_trip(client)
    assert created.status_code == 201

    data = client.get(f"/api/v1/trips/{created.json()['id']}/analysis?interval=25").json()

    assert data["trip"]["origin"] == CHICAGO | {"timezone": "America/Chicago"}
    assert [r["name"] for r in data["routes"]] == ["Route A", "Route B", "Route C"]
    durations = [r["duration_seconds"] for r in data["routes"]]
    assert durations == sorted(durations)

    departure = datetime.fromisoformat(data["trip"]["departure_at"])
    for route in data["routes"]:
        checkpoints = route["checkpoints"]
        etas = [datetime.fromisoformat(c["eta"]) for c in checkpoints]
        assert etas[0] == departure
        assert etas == sorted(etas)
        assert (etas[-1] - departure).total_seconds() == pytest.approx(
            route["duration_seconds"], abs=1
        )
        assert checkpoints[1]["mile"] == 25
        assert sum(route["miles_by_level"].values()) == pytest.approx(
            route["distance_miles"], abs=0.5
        )
        assert len(route["path"]) == len(route["path_seconds"])
        assert route["risk_segments"][0]["coordinates"][0] == route["path"][0]
        assert route["risk_segments"][-1]["coordinates"][-1] == route["path"][-1]
        assert checkpoints[-1]["timezone"] == "America/Denver"

    recommendation = data["recommendation"]
    assert sorted(recommendation["ranking"]) == [0, 1, 2]
    # The stub's storm sits on the northern routes.
    best = data["routes"][recommendation["route_id"]]
    assert best["miles_by_level"]["severe"] == min(
        r["miles_by_level"]["severe"]
        for r in data["routes"]
        if r["miles_by_level"]["no_travel"] == 0
    )


def test_changing_the_interval_does_not_request_routes_again(client, providers):
    trip_id = post_trip(client).json()["id"]
    routing_calls = providers.count("/routing/")
    counts = [
        len(
            client.get(f"/api/v1/trips/{trip_id}/analysis?interval={i}").json()["routes"][0][
                "checkpoints"
            ]
        )
        for i in (10, 25, 50)
    ]
    assert counts[0] > counts[1] > counts[2]
    assert providers.count("/routing/") == routing_calls

    weather_calls = providers.count("/v1/forecast")
    client.get(f"/api/v1/trips/{trip_id}/analysis?interval=10")
    assert providers.count("/v1/forecast") == weather_calls


def test_heavier_load_raises_wind_risk(client, providers):
    def windy(request):
        if "/v1/forecast" in str(request.url):
            from tools.stub_providers import respond

            _, body = respond(str(request.url))
            for location in body:
                location["hourly"]["wind_speed_10m"] = [46] * len(location["hourly"]["time"])
            return httpx.Response(200, json=body)
        return None

    providers.override = windy
    light = post_trip(client, load_weight_lb=30_000).json()["id"]
    heavy = post_trip(client, load_weight_lb=30_001).json()["id"]

    light_data = client.get(f"/api/v1/trips/{light}/analysis?interval=50").json()
    heavy_data = client.get(f"/api/v1/trips/{heavy}/analysis?interval=50").json()

    assert light_data["recommendation"]["route_id"] is not None
    assert light_data["routes"][0]["checkpoints"][0]["level"] == "severe"
    assert heavy_data["recommendation"]["route_id"] is None
    assert heavy_data["routes"][0]["checkpoints"][0]["level"] == "no_travel"
    assert heavy_data["routes"][0]["checkpoints"][0]["raised_by_load"] is True


def test_detours_fill_in_when_alternatives_are_missing(client, providers):
    def no_alternatives(request):
        if request.url.params.get("maxAlternatives") == "5":
            return httpx.Response(400, text='{"code": "COMPUTE_TIME_LIMIT_EXCEEDED"}')
        return None

    providers.override = no_alternatives
    trip_id = post_trip(client).json()["id"]
    assert Trip.objects.get(pk=trip_id).routes.count() == 3
    assert providers.count("circle(") == 2


def test_detours_that_double_back_are_not_offered(client, providers):
    def dead_end(request):
        url = str(request.url)
        if "/routing/" not in url:
            return None
        from tools.stub_providers import respond

        if "circle(" not in url:
            best = respond(url)[1]["routes"][0]
            dead_end.best = best
            return httpx.Response(200, json={"routes": [best]})
        # The same road, with a long branch north and back in the middle.
        route = copy.deepcopy(dead_end.best)
        points = route["legs"][0]["points"]
        middle = len(points) // 2
        base = points[middle]
        branch = [base | {"latitude": base["latitude"] + i * 0.1} for i in range(1, 15)]
        points[middle + 1 : middle + 1] = [*branch, *reversed(branch), base]
        del route["progress"]
        route["summary"]["lengthInMeters"] += 300_000
        route["summary"]["travelTimeInSeconds"] += 9_000
        return httpx.Response(200, json={"routes": [route]})

    providers.override = dead_end
    trip_id = post_trip(client).json()["id"]
    assert providers.count("circle(") == 6
    assert Trip.objects.get(pk=trip_id).routes.count() == 1


def test_the_fastest_distinct_routes_are_kept(client, providers):
    """Seen live: TomTom listed a route 332 miles longer ahead of better ones."""

    def slow_first(request):
        url = str(request.url)
        if "/routing/" not in url or "circle(" in url:
            return None
        from tools.stub_providers import respond

        _, body = respond(url)
        best, *others = body["routes"]
        far = copy.deepcopy(others[0])
        for point in far["legs"][0]["points"][1:-1]:
            point["latitude"] += 3
        for entry in [far["summary"], *far["progress"]]:
            entry["travelTimeInSeconds"] = round(entry["travelTimeInSeconds"] * 1.4)
        return httpx.Response(200, json={"routes": [best, far, *others]})

    providers.override = slow_first
    trip_id = post_trip(client).json()["id"]
    routes = client.get(f"/api/v1/trips/{trip_id}/analysis").json()["routes"]
    assert routes[2]["duration_seconds"] < routes[0]["duration_seconds"] * 1.25


def test_narrow_detours_are_tried_before_wide_ones(client, providers):
    def only_best(request):
        url = str(request.url)
        if "/routing/" not in url:
            return None
        from tools.stub_providers import respond

        # Every detour comes back as the same road, so the app has to try them all.
        plain = url.split("circle(")[0] if "circle(" not in url else None
        _, body = respond(url) if plain else (200, only_best.first)
        only_best.first = {"routes": body["routes"][:1]}
        return httpx.Response(200, json=only_best.first)

    providers.override = only_best
    assert post_trip(client).status_code == 201
    areas = [
        float(str(r.url.path).split("circle(")[1].split(",")[0])
        for r in providers.requests
        if "circle(" in r.url.path
    ]
    direct = (CHICAGO["latitude"] + DENVER["latitude"]) / 2
    distances = [abs(latitude - direct) for latitude in areas]
    assert len(distances) == 6
    assert max(distances[:2]) < min(distances[2:])


def test_fewer_than_three_routes_is_not_an_error(client, providers):
    def only_one(request):
        url = str(request.url)
        if "circle(" in url or "/routing/" not in url:
            return httpx.Response(500) if "circle(" in url else None
        from tools.stub_providers import respond

        _, body = respond(url)
        return httpx.Response(200, json={"routes": body["routes"][:1]})

    providers.override = only_one
    trip_id = post_trip(client, load_weight_lb=10_000).json()["id"]
    data = client.get(f"/api/v1/trips/{trip_id}/analysis").json()
    assert len(data["routes"]) == 1
    assert "only route" in data["recommendation"]["reason"]


def test_heatmap_covers_the_corridor_for_48_hours(client, providers):
    trip_id = post_trip(client).json()["id"]
    data = client.get(f"/api/v1/trips/{trip_id}/heatmap").json()

    points = len(data["points"])
    assert data["hours"] == 48
    for scores in data["layers"].values():
        assert len(scores) == points * 49
        assert all(0 <= s <= 250 for s in scores)
    latitudes = [lat for _, lat in data["points"]]
    assert min(latitudes) < 39.7 and max(latitudes) > 41.9


def places_looked_up(providers) -> int:
    return sum(
        len(request.url.params["latitude"].split(","))
        for request in providers.requests
        if "/v1/forecast" in str(request.url)
    )


def test_weather_lookups_stay_far_below_the_limit(client, providers):
    """Open-Meteo allows 600 places a minute and counts each one."""
    trip_id = post_trip(client).json()["id"]
    client.get(f"/api/v1/trips/{trip_id}/analysis")
    checkpoints = places_looked_up(providers)
    client.get(f"/api/v1/trips/{trip_id}/heatmap")
    assert places_looked_up(providers) - checkpoints <= 60
    assert places_looked_up(providers) <= 200


def test_editing_the_time_or_load_needs_no_new_weather(client, providers):
    def view(**changes):
        trip_id = post_trip(client, **changes).json()["id"]
        client.get(f"/api/v1/trips/{trip_id}/analysis")
        client.get(f"/api/v1/trips/{trip_id}/heatmap")
        return places_looked_up(providers)

    first = view()
    assert view(departure_local=local(hours=9), load_weight_lb=10_000) == first


def test_a_rate_limit_keeps_progress_and_says_when_to_retry(client, providers):
    trip_id = post_trip(client).json()["id"]
    allowed = [1]

    def limited(request):
        if "/v1/forecast" not in str(request.url):
            return None
        if allowed[0] > 0:
            allowed[0] -= 1
            return None
        return httpx.Response(
            429, json={"error": True, "reason": "Minutely API request limit exceeded."}
        )

    providers.override = limited
    url = f"/api/v1/trips/{trip_id}/analysis?interval=10"
    response = client.get(url)
    assert response.status_code == 503
    assert response["Retry-After"] == "20"
    assert error_of(response)["code"] == "provider_busy"

    providers.override = None
    before = places_looked_up(providers)
    assert client.get(url).status_code == 200
    second_attempt = places_looked_up(providers) - before
    cache.clear()
    before = places_looked_up(providers)
    client.get(url)
    assert places_looked_up(providers) - before == second_attempt + 50


def test_a_daily_limit_does_not_invite_a_retry(client, providers):
    trip_id = post_trip(client).json()["id"]
    providers.override = lambda request: httpx.Response(
        429, json={"reason": "Daily API request limit exceeded. Please try again tomorrow."}
    )
    response = client.get(f"/api/v1/trips/{trip_id}/analysis")
    assert "Retry-After" not in response
    assert "limit for today" in error_of(response)["message"]


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"load_weight_lb": -1}, "load_weight_lb"),
        ({"load_weight_lb": 100_001}, "load_weight_lb"),
        ({"destination": CHICAGO}, "destination"),
        ({"origin": CHICAGO | {"latitude": 61.2, "longitude": -149.9}}, "origin.label"),
        ({"departure_local": "tomorrow"}, "departure_local"),
        ({"departure_local": "2026-02-31T08:00"}, "departure_local"),
        ({"departure_local": local(hours=-2)}, "departure_local"),
        ({"departure_local": local(hours=24 * 11)}, "departure_local"),
    ],
)
def test_invalid_trips_name_the_field(client, providers, changes, field):
    response = post_trip(client, **changes)
    assert response.status_code == 400
    assert list(error_of(response)["fields"]) == [field]
    assert not providers.requests


def test_departure_is_read_in_the_origin_time_zone(client, providers):
    wall_clock = local(hours=5, zone="America/Los_Angeles")
    created = post_trip(client, origin=LOS_ANGELES, departure_local=wall_clock).json()
    trip = Trip.objects.get(pk=created["id"])
    expected = datetime.fromisoformat(wall_clock).replace(tzinfo=ZoneInfo("America/Los_Angeles"))
    assert trip.departure_at == expected


def test_long_trip_at_ten_miles_suggests_a_wider_interval(client, providers):
    trip_id = post_trip(client, origin=NEW_YORK, destination=LOS_ANGELES).json()["id"]
    response = client.get(f"/api/v1/trips/{trip_id}/analysis?interval=10")
    assert response.status_code == 422
    assert error_of(response)["code"] == "interval_too_fine"
    assert "25 miles" in error_of(response)["message"]
    assert client.get(f"/api/v1/trips/{trip_id}/analysis?interval=25").status_code == 200


@pytest.mark.parametrize(
    ("status", "body", "expected_status", "code"),
    [
        (400, "NO_ROUTE_FOUND", 422, "no_route"),
        (403, "", 502, "provider_unavailable"),
        (429, "", 503, "provider_busy"),
        (500, "", 502, "provider_unavailable"),
    ],
)
def test_provider_failures_become_clear_errors(
    client, providers, status, body, expected_status, code
):
    providers.override = lambda request: httpx.Response(status, text=body)
    response = post_trip(client)
    assert response.status_code == expected_status
    assert error_of(response)["code"] == code
    assert "secret-key" not in response.content.decode()
    assert Trip.objects.count() == 0


def test_unknown_and_expired_trips_are_not_found(client, providers):
    trip_id = post_trip(client).json()["id"]
    Trip.objects.update(expires_at=timezone.now())
    for missing in (trip_id, "00000000-0000-0000-0000-000000000000"):
        for page in ("analysis", "heatmap"):
            response = client.get(f"/api/v1/trips/{missing}/{page}")
            assert response.status_code == 404
            assert error_of(response)["code"] == "not_found"


def test_invalid_interval_is_rejected(client, providers):
    trip_id = post_trip(client).json()["id"]
    assert client.get(f"/api/v1/trips/{trip_id}/analysis?interval=5").status_code == 400


def closed_until(hours: float, wind_mph: float = 60):
    """Weather that closes every road until `hours` from now, then clears everywhere."""

    def override(request):
        if "/v1/forecast" not in str(request.url):
            return None
        from tools.stub_providers import respond

        clears_at = datetime.now(UTC) + timedelta(hours=hours)
        _, body = respond(str(request.url))
        for location in body if isinstance(body, list) else [body]:
            hourly = location["hourly"]
            times = [datetime.fromisoformat(t).replace(tzinfo=UTC) for t in hourly["time"]]
            hourly["wind_speed_10m"] = [wind_mph if t < clears_at else 5 for t in times]
            for name in ("rain", "showers", "snowfall"):
                hourly[name] = [0] * len(times)
        return httpx.Response(200, json=body)

    return override


def departures(client, trip_id, interval=25) -> dict:
    response = client.get(f"/api/v1/trips/{trip_id}/departures?interval={interval}")
    assert response.status_code == 200
    return response.json()


def test_departures_match_the_analysis_and_need_no_new_requests(client, providers):
    trip_id = post_trip(client).json()["id"]
    analysis = client.get(f"/api/v1/trips/{trip_id}/analysis?interval=10").json()
    before = len(providers.requests)
    data = departures(client, trip_id, interval=10)
    assert len(providers.requests) == before

    assert [o["wait_hours"] for o in data["options"]] == list(range(0, 25, 3))
    planned = data["options"][0]
    best_id = analysis["recommendation"]["ranking"][0]
    best_route = next(r for r in analysis["routes"] if r["id"] == best_id)
    assert planned["departure_at"] == analysis["trip"]["departure_at"]
    assert planned["route_id"] == best_id
    assert planned["route_name"] == best_route["name"]
    assert planned["arrival_at"] == best_route["arrival_at"]
    assert planned["miles_by_level"] == best_route["miles_by_level"]


def test_each_departure_matches_a_trip_planned_for_that_time(client, providers):
    """The comparison must promise what planning the later trip then shows."""
    start = datetime.now(ZoneInfo("America/Chicago")).replace(second=0, microsecond=0)
    trip_id = post_trip(client, departure_local=f"{start:%Y-%m-%dT%H:%M}").json()["id"]
    for option in departures(client, trip_id)["options"]:
        moment = datetime.fromisoformat(option["departure_at"])
        later = f"{moment.astimezone(ZoneInfo('America/Chicago')):%Y-%m-%dT%H:%M}"
        later_id = post_trip(client, departure_local=later).json()["id"]
        analysis = client.get(f"/api/v1/trips/{later_id}/analysis?interval=25").json()
        best = analysis["routes"][analysis["recommendation"]["ranking"][0]]
        assert option["miles_by_level"] == best["miles_by_level"]
        assert option["route_name"] == best["name"]
        assert option["is_safe"] is (analysis["recommendation"]["route_id"] is not None)


def test_waiting_is_advised_when_the_road_opens_later(client, providers):
    providers.override = closed_until(hours=8.5)
    trip_id = post_trip(client, departure_local=local(hours=1)).json()["id"]
    analysis = client.get(f"/api/v1/trips/{trip_id}/analysis").json()
    assert analysis["recommendation"]["route_id"] is None

    data = departures(client, trip_id)
    # Leaving 9 hours later is the first time the whole drive is in the clear.
    assert data["best_wait_hours"] == 9
    assert data["reason"] == "Every route has No Travel conditions at your planned time."
    assert [o["is_safe"] for o in data["options"]] == [False] * 3 + [True] * 6


def test_no_wait_is_advised_when_nothing_improves(client, providers):
    providers.override = closed_until(hours=0)
    data = departures(client, post_trip(client).json()["id"])
    assert data["best_wait_hours"] == 0
    assert data["reason"] == "Leaving up to 24 hours later would not be clearly safer."

    cache.clear()
    providers.override = closed_until(hours=1000)
    data = departures(client, post_trip(client).json()["id"])
    assert data["best_wait_hours"] == 0
    assert not any(option["is_safe"] for option in data["options"])
    assert "does not avoid No Travel" in data["reason"]


def test_departures_that_cannot_be_planned_are_left_out(client, providers):
    # Ten days ahead is the last time that can be planned.
    late = post_trip(client, departure_local=local(hours=24 * 10 - 7)).json()["id"]
    assert [o["wait_hours"] for o in departures(client, late)["options"]] == [0, 3, 6]

    # A link opened hours after it was made must not suggest a time in the past.
    old = post_trip(client).json()["id"]
    Trip.objects.filter(pk=old).update(departure_at=timezone.now() - timedelta(hours=7))
    assert [o["wait_hours"] for o in departures(client, old)["options"]][:2] == [0, 9]


def test_a_two_day_drive_has_weather_for_every_departure(client, providers):
    trip_id = post_trip(client, origin=NEW_YORK, destination=LOS_ANGELES).json()["id"]
    data = departures(client, trip_id, interval=50)
    assert len(data["options"]) == 9
    assert all(option["miles_by_level"]["unknown"] == 0 for option in data["options"])


def test_departures_report_the_same_errors_as_the_analysis(client, providers):
    trip_id = post_trip(client, origin=NEW_YORK, destination=LOS_ANGELES).json()["id"]
    response = client.get(f"/api/v1/trips/{trip_id}/departures?interval=10")
    assert response.status_code == 422
    assert error_of(response)["code"] == "interval_too_fine"
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/v1/trips/{missing}/departures").status_code == 404
    assert client.get(f"/api/v1/trips/{trip_id}/departures?interval=7").status_code == 400
