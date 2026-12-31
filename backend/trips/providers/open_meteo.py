from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from trips.domain.forecast import HourlyForecast

from .errors import ProviderUnavailable
from .http import DEFAULT_TIMEOUT, get_json
from .types import Coordinate

# `rain` covers large-scale systems only. `showers` is the convective part, so both are needed.
HOURLY_VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")


class OpenMeteoClient:
    """Open-Meteo forecast API. https://open-meteo.com/en/docs"""

    name = "Open-Meteo"

    def __init__(self, base_url: str, client: httpx.Client | None = None) -> None:
        self._base_url = base_url
        self._client = client or httpx.Client(timeout=DEFAULT_TIMEOUT)

    def hourly_forecasts(
        self, points: Sequence[Coordinate], start: datetime, hours: int
    ) -> list[HourlyForecast]:
        """Return one forecast per point, in order, from a whole UTC hour onwards."""
        if not points:
            return []
        payload = get_json(
            self._client,
            self.name,
            f"{self._base_url}/v1/forecast",
            {
                "latitude": ",".join(str(p.latitude) for p in points),
                "longitude": ",".join(str(p.longitude) for p in points),
                "hourly": ",".join(HOURLY_VARIABLES),
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "UTC",
                "start_hour": _hour(start),
                "end_hour": _hour(start + timedelta(hours=hours)),
            },
        )
        # A single location comes back as an object, several as a list.
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(points):
            raise ProviderUnavailable("Open-Meteo returned an unexpected response.")
        try:
            return [_parse(location["hourly"]) for location in locations]
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderUnavailable("Open-Meteo returned an unexpected response.") from None


def _hour(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:00")


def _parse(hourly: dict[str, list[Any]]) -> HourlyForecast:
    wind, gust, rain, showers, snow = (hourly[name] for name in HOURLY_VARIABLES)
    if not len(wind) == len(gust) == len(rain) == len(showers) == len(snow):
        raise ValueError("Hourly series have different lengths.")
    return HourlyForecast(
        start=datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=UTC),
        wind_mph=wind,
        gust_mph=gust,
        rain_in=[
            None if a is None or b is None else a + b for a, b in zip(rain, showers, strict=True)
        ],
        snow_in=snow,
    )
