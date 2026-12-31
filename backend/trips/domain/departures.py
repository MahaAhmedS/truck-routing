"""Whether leaving later would be clearly safer. Pure functions: no Django, no network."""

from collections.abc import Sequence

from .ranking import SIMILAR_AVERAGE_RISK, RouteTotals, danger_key, format_miles
from .risk import RiskLevel

WAIT_STEP_HOURS = 3
LONGEST_WAIT_HOURS = 24
WAITS_HOURS = range(0, LONGEST_WAIT_HOURS + 1, WAIT_STEP_HOURS)

# Nobody should sit for hours to avoid a mile or two, which is also within a forecast's error.
WORTHWHILE_MILES = 10


def severe_miles(totals: RouteTotals) -> int:
    """Miles without a forecast count as Severe, as they do when routes are ranked."""
    return round(totals.miles(RiskLevel.SEVERE) + totals.unknown_miles)


def high_miles(totals: RouteTotals) -> int:
    return round(totals.miles(RiskLevel.HIGH))


def is_clearly_safer(later: RouteTotals, sooner: RouteTotals) -> bool:
    """Judged in the order the routes are ranked, but only a real difference is worth a wait."""
    if later.has_no_travel or sooner.has_no_travel:
        return not later.has_no_travel
    if danger_key(later) > danger_key(sooner):
        return False
    severe_avoided = severe_miles(sooner) - severe_miles(later)
    high_avoided = high_miles(sooner) - high_miles(later)
    return (
        severe_avoided >= WORTHWHILE_MILES
        or severe_avoided + high_avoided >= WORTHWHILE_MILES
        or sooner.average_risk - later.average_risk > SIMILAR_AVERAGE_RISK
    )


def best_departure(options: Sequence[RouteTotals]) -> int:
    """Index of the departure to take, given the best route of each one, soonest first.

    It starts from the planned time and moves on only when a later one is clearly safer, so the
    driver never waits longer than the weather justifies.
    """
    if not options:
        raise ValueError("There are no departures to compare.")
    best = 0
    for index in range(1, len(options)):
        if is_clearly_safer(options[index], options[best]):
            best = index
    return best


def explain_wait(planned: RouteTotals, later: RouteTotals) -> str:
    """What waiting gains, and anything it costs."""
    if planned.has_no_travel:
        return "Every route has No Travel conditions at your planned time."
    changes = [
        (severe_miles(planned) - severe_miles(later), "Severe conditions"),
        (high_miles(planned) - high_miles(later), "High risk"),
    ]
    avoided = [f"{format_miles(miles)} of {label}" for miles, label in changes if miles > 0]
    added = [f"{format_miles(-miles)} more of {label}" for miles, label in changes if miles < 0]
    if not avoided:
        return "It has a clearly lower average risk."
    cost = f", but has {added[0]}" if added else ""
    return f"It avoids {' and '.join(avoided)}{cost}."
