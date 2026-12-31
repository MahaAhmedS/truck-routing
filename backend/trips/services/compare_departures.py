from dataclasses import dataclass
from datetime import datetime, timedelta

from django.utils import timezone

from trips.domain.departures import WAITS_HOURS, best_departure, explain_wait
from trips.domain.ranking import RouteTotals, rank, route_name
from trips.models import Trip

from .analyse_trip import SampledRoute, risk_levels, sample_routes
from .plan_trip import MAX_DAYS_AHEAD


@dataclass(frozen=True, slots=True)
class DepartureOption:
    """The best route when leaving at one time."""

    wait_hours: int
    departure_at: datetime
    arrival_at: datetime
    route_id: int
    route_name: str
    totals: RouteTotals

    @property
    def is_safe(self) -> bool:
        return not self.totals.has_no_travel


@dataclass(frozen=True, slots=True)
class DepartureComparison:
    best_wait_hours: int
    reason: str
    options: list[DepartureOption]


def compare_departures(trip: Trip, interval_miles: int) -> DepartureComparison:
    """Rate every route again for later departures, using the forecasts already fetched.

    Drive times stay those of the planned departure, because asking TomTom again for each time
    would be slow. Planning the trip for a later time gets its real traffic.
    """
    routes = sample_routes(trip, interval_miles)
    now = timezone.now()
    options = []
    for wait_hours in WAITS_HOURS:
        departure_at = trip.departure_at + timedelta(hours=wait_hours)
        # The planned time always stays, to compare with. Others must be times one can still plan.
        if wait_hours and not now <= departure_at <= now + timedelta(days=MAX_DAYS_AHEAD):
            continue
        options.append(_best_option(routes, wait_hours, departure_at, trip.load_weight_lb))

    best = options[best_departure([option.totals for option in options])]
    return DepartureComparison(best.wait_hours, _reason(options, best), options)


def _best_option(
    routes: list[SampledRoute], wait_hours: int, departure_at: datetime, load_weight_lb: int
) -> DepartureOption:
    totals = [
        route.totals(risk_levels(route.readings(departure_at, load_weight_lb))) for route in routes
    ]
    best = rank(totals)[0]
    route = routes[best]
    return DepartureOption(
        wait_hours=wait_hours,
        departure_at=departure_at,
        arrival_at=departure_at + timedelta(seconds=route.track.total_seconds),
        route_id=route.position,
        route_name=route_name(route.position),
        totals=totals[best],
    )


def _reason(options: list[DepartureOption], best: DepartureOption) -> str:
    planned, latest = options[0], options[-1]
    if best is not planned:
        return explain_wait(planned.totals, best.totals)
    if latest is planned:
        return "There is no later time to compare with."
    if not planned.is_safe:
        return f"Leaving up to {latest.wait_hours} hours later does not avoid No Travel conditions."
    return f"Leaving up to {latest.wait_hours} hours later would not be clearly safer."
