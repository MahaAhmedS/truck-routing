from dataclasses import dataclass
from datetime import datetime, timedelta

from django.utils import timezone

from trips.domain.checkpoints import INTERVALS_MILES, CheckpointSpan, place_checkpoints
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


def analyse_trip(trip: Trip, interval_miles: int) -> TripAnalysis:
    options: list[RouteOption] = list(trip.routes.all())
    tracks = [option.track for option in options]

    plans = []
    for track in tracks:
        spans = place_checkpoints(track.total_miles, interval_miles)
        plans.append([(span, track.at_mile(span.mile)) for span in spans])

    cells = {cell_for(p.latitude, p.longitude) for plan in plans for _, p in plan}
    if len(cells) > MAX_FORECAST_CELLS:
        coarser = [i for i in INTERVALS_MILES if i > interval_miles]
        raise IntervalTooFine(coarser[0] if coarser else None)

    window = ForecastWindow.for_trip(trip.departure_at, max(t.total_seconds for t in tracks))
    forecasts = get_forecasts(cells, window)

    routes = []
    for option, track, plan in zip(options, tracks, plans, strict=True):
        checkpoints = []
        for _, point in plan:
            eta = trip.departure_at + timedelta(seconds=point.second)
            weather = forecasts[cell_for(point.latitude, point.longitude)].at(eta)
            checkpoints.append(
                Checkpoint(
                    mile=point.mile,
                    latitude=point.latitude,
                    longitude=point.longitude,
                    timezone=timezone_at(point.latitude, point.longitude),
                    eta=eta,
                    weather=weather,
                    risk=assess(weather, trip.load_weight_lb) if weather else None,
                )
            )
        spans = [span for span, _ in plan]
        levels = [c.risk.level if c.risk else None for c in checkpoints]
        routes.append(
            RouteAnalysis(
                position=option.position,
                name=route_name(option.position),
                track=track,
                arrival_at=trip.departure_at + timedelta(seconds=track.total_seconds),
                totals=total_risk(
                    track.total_seconds,
                    [(s.length_miles, level) for s, level in zip(spans, levels, strict=True)],
                ),
                checkpoints=checkpoints,
                segments=_segments(track, spans, levels),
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
