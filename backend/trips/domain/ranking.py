"""Route totals, ranking and the reason behind the recommendation."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .risk import RiskLevel

# Average risks this close count as equal, so the faster route wins. On the 1-5 scale, 0.25 is a
# quarter of the route being one level worse.
SIMILAR_AVERAGE_RISK = 0.25


@dataclass(frozen=True, slots=True)
class RouteTotals:
    duration_seconds: float
    miles_by_level: dict[RiskLevel, float]
    unknown_miles: float

    @property
    def average_risk(self) -> float:
        """Mile-weighted mean on the 1-5 scale. Miles without data count as Severe."""
        weighted = sum(level * miles for level, miles in self.miles_by_level.items())
        total = sum(self.miles_by_level.values()) + self.unknown_miles
        return (weighted + RiskLevel.SEVERE * self.unknown_miles) / total if total else 0.0

    @property
    def has_no_travel(self) -> bool:
        return self.miles_by_level.get(RiskLevel.NO_TRAVEL, 0) > 0

    def miles(self, level: RiskLevel) -> float:
        return self.miles_by_level.get(level, 0.0)


@dataclass(frozen=True, slots=True)
class Recommendation:
    route_index: int | None  # None when no route is safe to drive.
    ranking: tuple[int, ...]  # Route indexes, best first.
    headline: str
    reason: str


def total_risk(
    duration_seconds: float, spans: Iterable[tuple[float, RiskLevel | None]]
) -> RouteTotals:
    miles_by_level: dict[RiskLevel, float] = {}
    unknown = 0.0
    for miles, level in spans:
        if level is None:
            unknown += miles
        else:
            miles_by_level[level] = miles_by_level.get(level, 0.0) + miles
    return RouteTotals(duration_seconds, miles_by_level, unknown)


def danger_key(totals: RouteTotals) -> tuple[float, ...]:
    """What always outranks travel time, best first: No Travel, then Severe, then High miles.

    Miles are compared whole, so a difference nobody would notice cannot decide.
    Miles without data count as Severe, so missing weather never looks safer than known weather.
    """
    return (
        totals.has_no_travel,
        round(totals.miles(RiskLevel.NO_TRAVEL)),
        round(totals.miles(RiskLevel.SEVERE) + totals.unknown_miles),
        round(totals.miles(RiskLevel.HIGH)),
    )


def rank(routes: Sequence[RouteTotals]) -> tuple[int, ...]:
    """Route indexes, best first."""
    remaining = list(range(len(routes)))
    order = []
    while remaining:
        best = _best_of(remaining, routes)
        order.append(best)
        remaining.remove(best)
    return tuple(order)


def _best_of(indexes: Sequence[int], routes: Sequence[RouteTotals]) -> int:
    """The brief's order, balancing its last two criteria: average risk and travel time.

    Every route is compared with the lowest average rather than rounded into steps. Rounding
    would let 1.14 and 1.16 decide while 1.05 and 1.14 count as equal.
    """
    least_danger = min(danger_key(routes[i]) for i in indexes)
    safest = [i for i in indexes if danger_key(routes[i]) == least_danger]
    limit = min(routes[i].average_risk for i in safest) + SIMILAR_AVERAGE_RISK
    similar = [i for i in safest if routes[i].average_risk <= limit]
    return min(similar, key=lambda i: (routes[i].duration_seconds, routes[i].average_risk))


def recommend(routes: Sequence[RouteTotals]) -> Recommendation:
    if not routes:
        raise ValueError("There are no routes to rank.")
    order = rank(routes)
    best_index = order[0]
    best = routes[best_index]

    if best.has_no_travel:
        return Recommendation(
            route_index=None,
            ranking=order,
            headline="No safe route at this departure time",
            reason=(
                "Every route passes through No Travel conditions for this load. "
                "Try a later departure."
            ),
        )
    return Recommendation(
        route_index=best_index,
        ranking=order,
        headline=f"Take {route_name(best_index)}",
        reason=_explain(best, routes),
    )


def route_name(index: int) -> str:
    return f"Route {chr(ord('A') + index)}"


def _explain(best: RouteTotals, routes: Sequence[RouteTotals]) -> str:
    fastest_index = min(range(len(routes)), key=lambda i: routes[i].duration_seconds)
    fastest = routes[fastest_index]
    exposure = _exposure(best)
    if len(routes) == 1:
        return f"This is the only route found. {exposure}"

    extra_minutes = round((best.duration_seconds - fastest.duration_seconds) / 60)
    if extra_minutes <= 0:
        if _has_lower_average(best, routes):
            return f"It is the fastest option, and its risk is close to the lowest. {exposure}"
        return f"It is the fastest option. {exposure}"

    best_key, fastest_key = danger_key(best), danger_key(fastest)
    name = route_name(fastest_index)
    if fastest.has_no_travel:
        gain = f"avoids {format_miles(fastest.miles(RiskLevel.NO_TRAVEL))} of No Travel conditions"
    elif best_key[2] < fastest_key[2]:
        gain = f"avoids {format_miles(fastest_key[2] - best_key[2])} of Severe conditions"
    elif best_key[3] < fastest_key[3]:
        gain = f"avoids {format_miles(fastest_key[3] - best_key[3])} of High risk"
    elif (moderate := _moderate(fastest) - _moderate(best)) >= 1:
        gain = f"avoids {format_miles(moderate)} of Moderate risk"
    else:
        gain = "has a lower average risk"
    return f"It {gain} compared with {name}, the fastest, and takes {_minutes(extra_minutes)} more."


def _has_lower_average(best: RouteTotals, routes: Sequence[RouteTotals]) -> bool:
    """Whether a route that is just as free of danger has a slightly lower average risk."""
    return any(
        danger_key(route) == danger_key(best) and best.average_risk - route.average_risk >= 0.01
        for route in routes
    )


def _moderate(totals: RouteTotals) -> float:
    return totals.miles(RiskLevel.MODERATE)


def _exposure(totals: RouteTotals) -> str:
    parts = [
        f"{format_miles(miles)} of {label}"
        for label, miles in (
            ("Severe", totals.miles(RiskLevel.SEVERE)),
            ("High", totals.miles(RiskLevel.HIGH)),
        )
        if miles > 0
    ]
    if totals.unknown_miles > 0:
        parts.append(f"{format_miles(totals.unknown_miles)} with no forecast")
    if parts:
        return f"It includes {' and '.join(parts)}."
    return "It has no Severe or High risk miles."


def format_miles(value: float) -> str:
    rounded = max(1, round(value))
    return f"{rounded:,} mile{'' if rounded == 1 else 's'}"


def _minutes(value: int) -> str:
    hours, minutes = divmod(value, 60)
    return " ".join(p for p in (hours and f"{hours} h", minutes and f"{minutes} min") if p)
