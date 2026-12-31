"""Weather risk rules from the brief. Pure functions: no Django, no network."""

from bisect import bisect_right
from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 1
    MODERATE = 2
    HIGH = 3
    SEVERE = 4
    NO_TRAVEL = 5


class Condition:
    WIND = "wind"
    RAIN = "rain"
    SNOW = "snow"


@dataclass(frozen=True, slots=True)
class Weather:
    """Sustained wind in mph, rain and snow in inches per hour. Gusts are informational."""

    wind_mph: float
    gust_mph: float
    rain_in_per_hour: float
    snow_in_per_hour: float


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    level: RiskLevel
    drivers: tuple[str, ...]  # Conditions responsible for the level. Empty when Low.
    raised_by_load: bool


# Lower bounds of Moderate, High, Severe and No Travel. A shared boundary takes the higher level.
WIND_BOUNDS_MPH = (25.0, 35.0, 45.0, 55.0)
RAIN_BOUNDS = (0.10, 0.25, 0.50, 1.00)
SNOW_BOUNDS = (0.5, 1.0, 2.0, 3.0)

SEVERE_WIND_MAX_LOAD_LB = 30_000
HIGH_WIND_MAX_LOAD_LB = 40_000


def classify_wind(mph: float, load_lb: float = 0) -> RiskLevel:
    level = RiskLevel(bisect_right(WIND_BOUNDS_MPH, mph) + 1)
    if level is RiskLevel.SEVERE and load_lb > SEVERE_WIND_MAX_LOAD_LB:
        return RiskLevel.NO_TRAVEL
    if level is RiskLevel.HIGH and load_lb > HIGH_WIND_MAX_LOAD_LB:
        return RiskLevel.SEVERE
    return level


def classify_rain(inches_per_hour: float) -> RiskLevel:
    return _classify_precipitation(inches_per_hour, RAIN_BOUNDS)


def classify_snow(inches_per_hour: float) -> RiskLevel:
    return _classify_precipitation(inches_per_hour, SNOW_BOUNDS)


def assess(weather: Weather, load_lb: float) -> RiskAssessment:
    """Overall risk is the worst single condition."""
    levels = {
        Condition.WIND: classify_wind(weather.wind_mph, load_lb),
        Condition.RAIN: classify_rain(weather.rain_in_per_hour),
        Condition.SNOW: classify_snow(weather.snow_in_per_hour),
    }
    worst = max(levels.values())
    without_load = max(
        classify_wind(weather.wind_mph), levels[Condition.RAIN], levels[Condition.SNOW]
    )
    drivers = tuple(name for name, level in levels.items() if level == worst)
    return RiskAssessment(
        level=worst,
        drivers=drivers if worst > RiskLevel.LOW else (),
        raised_by_load=worst > without_load,
    )


def wind_severity(mph: float, load_lb: float = 0) -> float:
    """Wind on the continuous severity scale, including any increase from the load rules."""
    base = _severity(mph, WIND_BOUNDS_MPH)
    raised_by = classify_wind(mph, load_lb) - classify_wind(mph)
    return min(base + raised_by, float(RiskLevel.NO_TRAVEL))


def rain_severity(inches_per_hour: float) -> float:
    return _severity(inches_per_hour, RAIN_BOUNDS)


def snow_severity(inches_per_hour: float) -> float:
    return _severity(inches_per_hour, SNOW_BOUNDS)


def _classify_precipitation(value: float, bounds: tuple[float, ...]) -> RiskLevel:
    # The brief writes No Travel as strictly "more than", so the top bound itself is Severe.
    if value == bounds[-1]:
        return RiskLevel.SEVERE
    return RiskLevel(bisect_right(bounds, value) + 1)


def _severity(value: float, bounds: tuple[float, ...]) -> float:
    """Map a reading to 0-5 so the heatmap can blend smoothly.

    0-1 is Low, 1-2 Moderate, 2-3 High, 3-4 Severe and 4-5 No Travel.
    """
    band = bisect_right(bounds, value)
    low = bounds[band - 1] if band else 0.0
    high = bounds[band] if band < len(bounds) else low + (bounds[-1] - bounds[-2])
    return band + min(max((value - low) / (high - low), 0.0), 1.0)
