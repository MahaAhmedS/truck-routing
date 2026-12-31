from dataclasses import dataclass
from datetime import datetime, timedelta

from trips.domain.corridor import Corridor, build_corridor
from trips.domain.risk import Weather, rain_severity, snow_severity, wind_severity
from trips.models import Trip

from .weather import HEATMAP_HOURS, ForecastWindow, get_forecasts

# The default checkpoint interval, so these forecasts are usually cached already.
ROAD_EVERY_MILES = 25
MAX_EXTRA_POINTS = 60
SCORE_SCALE = 50  # Severity runs from 0 to 5, so scores fit in a byte.
NO_DATA = -1
LAYERS = ("risk", "wind", "rain", "snow")


@dataclass(frozen=True, slots=True)
class Heatmap:
    corridor: Corridor
    start_at: datetime
    hours: int
    # Per layer: every point for hour 0, then every point for hour 1, and so on.
    layers: dict[str, list[int]]


def build_heatmap(trip: Trip) -> Heatmap:
    tracks = [option.track for option in trip.routes.all()]
    corridor = build_corridor(tracks, ROAD_EVERY_MILES, MAX_EXTRA_POINTS)
    window = ForecastWindow.for_trip(trip.departure_at, max(t.total_seconds for t in tracks))
    forecasts = get_forecasts(corridor.points, window)

    layers: dict[str, list[int]] = {name: [] for name in LAYERS}
    for hour in range(HEATMAP_HOURS + 1):
        moment = trip.departure_at + timedelta(hours=hour)
        for point in corridor.points:
            scores = _scores(forecasts[point].at(moment), trip.load_weight_lb)
            for name, score in zip(LAYERS, scores, strict=True):
                layers[name].append(score)
    return Heatmap(corridor, trip.departure_at, HEATMAP_HOURS, layers)


def _scores(weather: Weather | None, load_lb: int) -> tuple[int, int, int, int]:
    if weather is None:
        return NO_DATA, NO_DATA, NO_DATA, NO_DATA
    rain = rain_severity(weather.rain_in_per_hour)
    snow = snow_severity(weather.snow_in_per_hour)
    risk = max(wind_severity(weather.wind_mph, load_lb), rain, snow)
    return tuple(
        round(s * SCORE_SCALE) for s in (risk, wind_severity(weather.wind_mph), rain, snow)
    )
