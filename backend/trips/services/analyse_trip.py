from dataclasses import dataclass
from datetime import datetime, timedelta

from django.utils import timezone

from trips.domain.checkpoints import INTERVALS_MILES, CheckpointSpan, place_checkpoints
from trips.domain.forecast import HourlyForecast
from trips.domain.ranking import Recommendation, RouteTotals, recommend, route_name, total_risk
from trips.domain.risk import RiskAssessment, RiskLevel, Weather, assess
from trips.domain.track import Track, TrackPoint
from trips.models import RouteOption, Trip

from .geography import timezone_at
from .weather import ForecastWindow, cell_for, get_forecasts

# Leaves room for the heatmap inside Open-Meteo's 600 lookups a minute.
MAX_FORECAST_CELLS = 400


class IntervalTooFine(Exception):
    def __init__(self, suggestion: int | None) -> None:
        advice = f"Use {suggestion} miles instead." if suggestion else "Try a shorter trip."
        super().__init__(f"This trip is too long to check at that interval. {advice}")


@dataclass(frozen=True, slots=True)
class Checkpoint:
    mile: float
    latitude: float
    longitude: float
    timezone: str
    eta: datetime
    weather: Weather | None
    risk: RiskAssessment | None


@dataclass(frozen=True, slots=True)
class RiskSegment:
    """A stretch of road with one risk level. The level is None without a forecast."""

    level: RiskLevel | None
    points: list[TrackPoint]


@dataclass(frozen=True, slots=True)
class RouteAnalysis:
    position: int
    name: str
    track: Track
    arrival_at: datetime
    totals: RouteTotals
    checkpoints: list[Checkpoint]
    segments: list[RiskSegment]


@dataclass(frozen=True, slots=True)
class TripAnalysis:
    trip: Trip
    interval_miles: int
    generated_at: datetime
    routes: list[RouteAnalysis]
    recommendation: Recommendation


@dataclass(frozen=True, slots=True)
class SampledRoute:
    """A route, where its weather is checked, and the forecasts for those places."""

    position: int
    track: Track
    spans: list[CheckpointSpan]
    points: list[TrackPoint]
    forecasts: list[HourlyForecast]

    def readings(
        self, departure_at: datetime, load_weight_lb: int
    ) -> list[tuple[datetime, Weather | None, RiskAssessment | None]]:
        """Arrival time, weather and risk at each checkpoint when leaving at `departure_at`."""
        result = []
        for point, forecast in zip(self.points, self.forecasts, strict=True):
            eta = departure_at + timedelta(seconds=point.second)
            weather = forecast.at(eta)
            result.append((eta, weather, assess(weather, load_weight_lb) if weather else None))
        return result

    def totals(self, levels: list[RiskLevel | None]) -> RouteTotals:
        miles = [span.length_miles for span in self.spans]
        return total_risk(self.track.total_seconds, zip(miles, levels, strict=True))


def sample_routes(trip: Trip, interval_miles: int) -> list[SampledRoute]:
    options: list[RouteOption] = list(trip.routes.all())
    tracks = [option.track for option in options]
    spans = [place_checkpoints(track.total_miles, interval_miles) for track in tracks]
    points = [
        [track.at_mile(span.mile) for span in route_spans]
        for track, route_spans in zip(tracks, spans, strict=True)
    ]

    cells = {cell_for(p.latitude, p.longitude) for route_points in points for p in route_points}
    if len(cells) > MAX_FORECAST_CELLS:
        coarser = [i for i in INTERVALS_MILES if i > interval_miles]
        raise IntervalTooFine(coarser[0] if coarser else None)

    window = ForecastWindow.for_trip(trip.departure_at, max(t.total_seconds for t in tracks))
    forecasts = get_forecasts(cells, window)
    return [
        SampledRoute(
            position=option.position,
            track=track,
            spans=route_spans,
            points=route_points,
            forecasts=[forecasts[cell_for(p.latitude, p.longitude)] for p in route_points],
        )
        for option, track, route_spans, route_points in zip(
            options, tracks, spans, points, strict=True
        )
    ]


def risk_levels(
    readings: list[tuple[datetime, Weather | None, RiskAssessment | None]],
) -> list[RiskLevel | None]:
    return [risk.level if risk else None for _, _, risk in readings]


def analyse_trip(trip: Trip, interval_miles: int) -> TripAnalysis:
    routes = []
    for sampled in sample_routes(trip, interval_miles):
        readings = sampled.readings(trip.departure_at, trip.load_weight_lb)
        levels = risk_levels(readings)
        routes.append(
            RouteAnalysis(
                position=sampled.position,
                name=route_name(sampled.position),
                track=sampled.track,
                arrival_at=trip.departure_at + timedelta(seconds=sampled.track.total_seconds),
                totals=sampled.totals(levels),
                checkpoints=[
                    Checkpoint(
                        mile=point.mile,
                        latitude=point.latitude,
                        longitude=point.longitude,
                        timezone=timezone_at(point.latitude, point.longitude),
                        eta=eta,
                        weather=weather,
                        risk=risk,
                    )
                    for point, (eta, weather, risk) in zip(sampled.points, readings, strict=True)
                ],
                segments=_segments(sampled.track, sampled.spans, levels),
            )
        )

    return TripAnalysis(
        trip=trip,
        interval_miles=interval_miles,
        generated_at=timezone.now(),
        routes=routes,
        recommendation=recommend([route.totals for route in routes]),
    )


def _segments(
    track: Track, spans: list[CheckpointSpan], levels: list[RiskLevel | None]
) -> list[RiskSegment]:
    """Split the route by risk, joining neighbours that share a level."""
    merged: list[tuple[RiskLevel | None, float, float]] = []
    for span, level in zip(spans, levels, strict=True):
        if merged and merged[-1][0] == level:
            merged[-1] = (level, merged[-1][1], span.to_mile)
        else:
            merged.append((level, span.from_mile, span.to_mile))
    return [RiskSegment(level, track.between(start, end)) for level, start, end in merged]
