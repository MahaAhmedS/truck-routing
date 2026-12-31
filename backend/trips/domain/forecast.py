"""Hourly forecasts and how to read them at a given moment."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from .risk import Weather

HOUR = timedelta(hours=1)

# The precision the brief's thresholds use. Readings are rounded once, here, so the number a
# driver sees is always the number that was rated.
WIND_DECIMALS, RAIN_DECIMALS, SNOW_DECIMALS = 0, 2, 1


def _round_half_up(value: float, decimals: int) -> float:
    scale = 10**decimals
    # Nudge past floating-point noise such as 0.285 being stored as 0.28499999.
    return math.floor(value * scale + 0.5 + 1e-9) / scale


@dataclass(frozen=True, slots=True)
class HourlyForecast:
    """Values at consecutive hours from `start`.

    Wind is the value at that instant. Gust, rain and snow describe the hour that ended there.
    """

    start: datetime
    wind_mph: Sequence[float | None]
    gust_mph: Sequence[float | None]
    rain_in: Sequence[float | None]
    snow_in: Sequence[float | None]

    def at(self, moment: datetime) -> Weather | None:
        """Weather at a moment, or None when the forecast does not cover it."""
        hours = (moment - self.start) / HOUR
        index = int(hours // 1)
        if index < 0 or index + 1 >= len(self.wind_mph):
            return None
        fraction = hours - index
        # At 14:20 the truck is inside the hour that is reported at 15:00.
        values = (
            self.wind_mph[index],
            self.wind_mph[index + 1],
            self.gust_mph[index + 1],
            self.rain_in[index + 1],
            self.snow_in[index + 1],
        )
        if any(value is None for value in values):
            return None
        wind_before, wind_after, gust, rain, snow = values
        return Weather(
            wind_mph=_round_half_up(
                wind_before + (wind_after - wind_before) * fraction, WIND_DECIMALS
            ),
            gust_mph=_round_half_up(gust, WIND_DECIMALS),
            rain_in_per_hour=_round_half_up(rain, RAIN_DECIMALS),
            snow_in_per_hour=_round_half_up(snow, SNOW_DECIMALS),
        )
