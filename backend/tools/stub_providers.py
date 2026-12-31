"""Offline stand-ins for TomTom and Open-Meteo, used by the tests and for local demos.

Run `python -m tools.stub_providers`, then start Django with
TOMTOM_BASE_URL and OPEN_METEO_BASE_URL set to http://127.0.0.1:9000.
The routes and the storm are invented. Never use this in production.
"""

import json
import math
import re
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

PLACES = [
    ("Chicago, IL", 41.8781, -87.6298),
    ("Denver, CO", 39.7392, -104.9903),
    ("Des Moines, IA", 41.5868, -93.6250),
    ("Kansas City, MO", 39.0997, -94.5786),
    ("Los Angeles, CA", 34.0522, -118.2437),
    ("New York, NY", 40.7128, -74.0060),
    ("Omaha, NE", 41.2565, -95.9345),
]
ROAD_FACTOR = 1.12
METERS_PER_SECOND = 26.0


def respond(url: str) -> tuple[int, object]:
    """Answer a provider URL with a status and a JSON body."""
    parts = urlsplit(url)
    query = {name: values[0] for name, values in parse_qs(parts.query).items()}
    if parts.path.startswith("/routing/"):
        return 200, routes(unquote(parts.path), int(query.get("maxAlternatives", 0)))
    if parts.path.startswith("/search/"):
        text = unquote(parts.path.split("/search/2/search/")[1]).removesuffix(".json")
        return 200, places(text)
    if parts.path == "/v1/forecast":
        return 200, forecasts(query)
    return 404, {}


def places(text: str) -> dict:
    return {
        "results": [
            {
                "type": "Geography",
                "address": {"freeformAddress": label},
                "position": {"lat": lat, "lon": lon},
            }
            for label, lat, lon in PLACES
            if text.lower() in label.lower()
        ]
    }


def routes(path: str, alternatives: int) -> dict:
    pairs = re.findall(r"(-?\d+\.\d+),(-?\d+\.\d+)", path)
    points = [(float(lat), float(lon)) for lat, lon in pairs]
    origin, destination = points[0], points[-1]
    if len(points) == 3:
        above_line = points[1][0] > (origin[0] + destination[0]) / 2
        return {"routes": [_route(origin, destination, 0.17 if above_line else -0.15)]}
    return {
        "routes": [
            _route(origin, destination, bulge) for bulge in (0.02, 0.17, -0.15)[: 1 + alternatives]
        ]
    }


def _route(origin, destination, bulge: float) -> dict:
    d_lat, d_lon = destination[0] - origin[0], destination[1] - origin[1]
    count = max(40, int(math.hypot(d_lat, d_lon) * 30))
    points = []
    for i in range(count + 1):
        t = i / count
        curve = math.sin(math.pi * t) * bulge + math.sin(t * 40) * 0.004 * math.sin(math.pi * t)
        points.append(
            {
                "latitude": round(origin[0] + d_lat * t - d_lon * curve * 0.7, 5),
                "longitude": round(origin[1] + d_lon * t + d_lat * curve, 5),
            }
        )
    meters = [0.0]
    for a, b in zip(points, points[1:], strict=False):
        meters.append(meters[-1] + _meters(a, b) * ROAD_FACTOR)
    progress = [
        {
            "pointIndex": i,
            "distanceInMeters": round(meters[i]),
            "travelTimeInSeconds": round(meters[i] / METERS_PER_SECOND),
        }
        for i in sorted({*range(0, count, 7), count})
    ]
    summary = {
        "lengthInMeters": round(meters[-1]),
        "travelTimeInSeconds": round(meters[-1] / METERS_PER_SECOND),
    }
    return {"summary": summary, "legs": [{"points": points}], "progress": progress}


def _meters(a: dict, b: dict) -> float:
    lat = math.radians((a["latitude"] + b["latitude"]) / 2)
    d_lat = a["latitude"] - b["latitude"]
    d_lon = (a["longitude"] - b["longitude"]) * math.cos(lat)
    return math.hypot(d_lat, d_lon) * 111_195


def forecasts(query: dict[str, str]) -> list[dict] | dict:
    latitudes = [float(v) for v in query["latitude"].split(",")]
    longitudes = [float(v) for v in query["longitude"].split(",")]
    start = datetime.fromisoformat(query["start_hour"]).replace(tzinfo=UTC)
    end = datetime.fromisoformat(query["end_hour"]).replace(tzinfo=UTC)
    hours = [
        start + timedelta(hours=h) for h in range(int((end - start).total_seconds() // 3600) + 1)
    ]
    result = [
        {"hourly": _hourly(lat, lon, hours)} for lat, lon in zip(latitudes, longitudes, strict=True)
    ]
    return result if len(result) > 1 else result[0]


def _hourly(latitude: float, longitude: float, hours: list[datetime]) -> dict:
    series = {
        name: []
        for name in ("time", "wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
    }
    now = datetime.now(UTC)
    for hour in hours:
        # Tied to the clock, so the storm is in the same place however it is asked for.
        i = (hour - now).total_seconds() / 3600
        # A storm crosses Iowa eastwards while snow falls over the high plains.
        storm = _bump(latitude, longitude, 41.9, -96.5 + i * 0.22, 1.5, 2.6)
        snow = _bump(latitude, longitude, 41.0, -103.0 + i * 0.05, 1.3, 2.0)
        wind = 9 + 41 * storm + 14 * snow
        series["time"].append(hour.strftime("%Y-%m-%dT%H:%M"))
        series["wind_speed_10m"].append(round(wind, 1))
        series["wind_gusts_10m"].append(round(wind * 1.4, 1))
        series["rain"].append(round(0.35 * storm, 3))
        series["showers"].append(round(0.2 * storm**2, 3))
        series["snowfall"].append(round(1.3 * snow, 3))
    return series


def _bump(lat, lon, center_lat, center_lon, lat_width, lon_width) -> float:
    return math.exp(
        -(((lat - center_lat) / lat_width) ** 2) - ((lon - center_lon) / lon_width) ** 2
    )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        status, body = respond(self.path)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *args) -> None:
        pass


if __name__ == "__main__":
    print("Stub providers on http://127.0.0.1:9000")
    ThreadingHTTPServer(("127.0.0.1", 9000), Handler).serve_forever()
