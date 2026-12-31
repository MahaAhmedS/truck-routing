from datetime import UTC, datetime, timedelta

import pytest

from trips.domain.checkpoints import place_checkpoints
from trips.domain.corridor import build_corridor
from trips.domain.departures import best_departure, explain_wait, is_clearly_safer
from trips.domain.forecast import HourlyForecast
from trips.domain.ranking import recommend, total_risk
from trips.domain.risk import (
    RiskLevel,
    Weather,
    assess,
    classify_rain,
    classify_snow,
    classify_wind,
    rain_severity,
    snow_severity,
    wind_severity,
)
from trips.domain.track import (
    Track,
    TrackPoint,
    miles_between,
    similarity,
    simplify,
    worst_local_detour,
)

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0, LOW),
        (24.9, LOW),
        (25, MODERATE),
        (34, MODERATE),
        (34.5, MODERATE),
        (35, HIGH),
        (44.9, HIGH),
        (45, SEVERE),
        (54.9, SEVERE),
        (55, NO_TRAVEL),
        (90, NO_TRAVEL),
    ],
)
def test_wind_thresholds_without_load(mph, expected):
    assert classify_wind(mph) is expected


@pytest.mark.parametrize(
    ("mph", "load", "expected"),
    [
        (34.9, 80_000, MODERATE),
        (35, 40_000, HIGH),
        (35, 40_001, SEVERE),
        (44.9, 40_001, SEVERE),
        (45, 30_000, SEVERE),
        (45, 30_001, NO_TRAVEL),
        (54.9, 30_001, NO_TRAVEL),
        (55, 0, NO_TRAVEL),
    ],
)
def test_load_rules(mph, load, expected):
    assert classify_wind(mph, load) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0.09, LOW),
        (0.10, MODERATE),
        (0.24, MODERATE),
        (0.25, HIGH),
        (0.50, SEVERE),
        (1.00, SEVERE),
        (1.01, NO_TRAVEL),
    ],
)
def test_rain_thresholds(rate, expected):
    assert classify_rain(rate) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0.49, LOW),
        (0.5, MODERATE),
        (1.0, HIGH),
        (2.0, SEVERE),
        (3.0, SEVERE),
        (3.01, NO_TRAVEL),
    ],
)
def test_snow_thresholds(rate, expected):
    assert classify_snow(rate) is expected


def test_overall_risk_is_the_worst_condition():
    result = assess(Weather(26, 40, 0.3, 0), load_lb=10_000)
    assert result.level is HIGH
    assert result.drivers == ("rain",)
    assert not result.raised_by_load


def test_load_is_reported_only_when_it_changes_the_result():
    assert assess(Weather(46, 60, 0, 0), 35_000).raised_by_load
    assert not assess(Weather(56, 60, 0, 0), 35_000).raised_by_load
    # Rain alone is already Severe, so raising the wind to Severe changes nothing.
    assert not assess(Weather(36, 40, 0.6, 0), 45_000).raised_by_load


def test_gusts_do_not_change_the_level():
    assert assess(Weather(10, 80, 0, 0), 45_000).level is LOW


@pytest.mark.parametrize("load", [0, 35_000, 45_000])
def test_severity_scale_matches_the_levels(load):
    for tenth in range(0, 700):
        mph = tenth / 10
        assert min(int(wind_severity(mph, load)) + 1, 5) == classify_wind(mph, load)
    for hundredth in range(0, 400):
        rate = hundredth / 100
        if rate != 1.0:
            assert min(int(rain_severity(rate)) + 1, 5) == classify_rain(rate)
        if rate != 3.0:
            assert min(int(snow_severity(rate)) + 1, 5) == classify_snow(rate)


@pytest.mark.parametrize("interval", [10, 25, 50])
@pytest.mark.parametrize("total", [4, 10, 100, 247.3, 2800.9])
def test_checkpoint_spans_cover_the_whole_route(total, interval):
    spans = place_checkpoints(total, interval)

    assert spans[0].mile == 0
    assert spans[-1].mile == total
    assert sum(s.length_miles for s in spans) == pytest.approx(total)
    assert all(b.mile - a.mile <= interval + 1e-9 for a, b in zip(spans, spans[1:], strict=False))
    assert all(a.to_mile == b.from_mile for a, b in zip(spans, spans[1:], strict=False))


def test_checkpoints_are_at_exact_intervals():
    assert [s.mile for s in place_checkpoints(100, 25)] == [0, 25, 50, 75, 100]
    assert [s.mile for s in place_checkpoints(60, 25)] == [0, 25, 50, 60]


def totals(minutes, unknown=0.0, **miles):
    spans = [(value, RiskLevel[name.upper()]) for name, value in miles.items()]
    return total_risk(minutes * 60, [*spans, (unknown, None)] if unknown else spans)


def test_fewest_severe_miles_wins_first():
    fast = totals(100, low=60, severe=40)
    slow = totals(300, low=60, high=100)
    result = recommend([fast, slow])
    assert result.route_index == 1
    assert result.reason == (
        "It avoids 40 miles of Severe conditions compared with Route A, the fastest, "
        "and takes 3 h 20 min more."
    )


def test_high_miles_then_average_risk_then_time_break_ties():
    assert recommend([totals(1, low=90, high=10), totals(9, low=95, high=5)]).route_index == 1
    assert recommend([totals(1, moderate=100), totals(9, low=100)]).route_index == 1
    assert recommend([totals(9, low=100), totals(5, low=120)]).route_index == 1


def test_the_reason_names_moderate_miles_when_they_decide():
    result = recommend([totals(400, low=200, moderate=239), totals(540, low=507)])
    assert result.route_index == 1
    assert "avoids 239 miles of Moderate risk" in result.reason


def test_a_small_gain_in_average_risk_is_not_worth_hours():
    # Seen live, Los Angeles to Las Vegas: 3 h 48 min longer to avoid 25 Moderate miles.
    fast = totals(270, low=244, moderate=25)
    middle = totals(420, low=299, moderate=100)
    slow = totals(498, low=490)
    result = recommend([fast, middle, slow])
    # The middle route's average is just over 0.25 above the slow one's, so it comes last.
    assert result.ranking == (0, 2, 1)
    assert "its risk is close to the lowest" in result.reason


def test_the_balance_has_a_limit():
    assert recommend([totals(100, low=75, moderate=25), totals(200, low=100)]).route_index == 0
    assert recommend([totals(100, low=74, moderate=26), totals(200, low=100)]).route_index == 1


def test_severe_and_high_miles_still_outrank_any_amount_of_time():
    assert recommend([totals(100, low=998, high=2), totals(900, low=1000)]).route_index == 1
    assert recommend([totals(100, low=998, severe=2), totals(900, high=1000)]).route_index == 1


def test_trivial_risk_differences_do_not_outrank_time():
    a = totals(100, low=1000, high=0.3)
    b = totals(160, low=1000)
    assert recommend([a, b]).route_index == 0


def test_no_travel_ranks_below_any_amount_of_severe():
    blocked = totals(100, low=99, no_travel=0.2)
    severe = totals(500, severe=400)
    result = recommend([blocked, severe])
    assert result.route_index == 1
    assert result.ranking == (1, 0)


def test_no_recommendation_when_every_route_is_blocked():
    result = recommend([totals(100, no_travel=30), totals(200, low=9, no_travel=10)])
    assert result.route_index is None
    assert result.ranking == (1, 0)
    assert result.headline == "No safe route at this departure time"


def test_missing_weather_never_looks_safer_than_known_weather():
    unknown = totals(100, low=50, unknown=50)
    known = totals(200, low=80, high=20)
    assert recommend([unknown, known]).route_index == 1
    assert unknown.average_risk == pytest.approx(2.5)


START = datetime(2026, 12, 31, 14, tzinfo=UTC)


def test_forecast_uses_the_hour_the_truck_is_in():
    series = HourlyForecast(START, [10, 20, 30], [15, 25, 35], [0.0, 0.3, 0.9], [0, 0, 0])

    weather = series.at(START + timedelta(minutes=15))
    assert weather.wind_mph == 13  # 12.5, rounded
    assert weather.rain_in_per_hour == 0.3
    assert weather.gust_mph == 25

    assert series.at(START + timedelta(hours=1)).rain_in_per_hour == 0.9


def test_forecast_gaps_are_unknown_not_calm():
    series = HourlyForecast(START, [10, 20, 30], [1, 1, 1], [0, None, 0], [0, 0, 0])
    assert series.at(START) is None
    assert series.at(START + timedelta(hours=1)) is not None
    assert series.at(START + timedelta(hours=2)) is None
    assert series.at(START - timedelta(minutes=1)) is None


def line(latitude=40.0, points=11):
    return [TrackPoint(latitude, -100 + i * 0.1, i * 5.0, i * 300.0) for i in range(points)]


def test_track_interpolates_and_slices():
    track = Track(line())
    middle = track.at_mile(12.5)
    assert middle.longitude == pytest.approx(-99.75)
    assert middle.second == pytest.approx(750)
    assert track.at_mile(999).mile == 50

    part = track.between(7, 20)
    assert [p.mile for p in part] == [7, 10, 15, 20]


def test_simplify_keeps_shape_and_ends():
    points = line()
    assert simplify(points) == [points[0], points[-1]]
    bent = [*points[:5], TrackPoint(40.5, -99.5, 25, 1500), *points[6:]]
    assert bent[5] in simplify(bent)


def test_similarity():
    assert similarity(Track(line()), Track(line())) == 1
    assert similarity(Track(line()), Track(line(41))) == 0


def test_ratings_match_the_rounded_values_that_are_shown():
    def reading(**changes):
        values = {"wind_mph": 0, "gust_mph": 0, "rain_in": 0, "snow_in": 0} | changes
        return HourlyForecast(START, **{k: [v, v] for k, v in values.items()}).at(START)

    # Seen live: 0.496 was shown as 0.5 but rated Low.
    snow = reading(snow_in=0.496)
    assert (snow.snow_in_per_hour, assess(snow, 0).level) == (0.5, MODERATE)
    rain = reading(rain_in=0.246)
    assert (rain.rain_in_per_hour, assess(rain, 0).level) == (0.25, HIGH)
    # The brief's wind bands are whole numbers: 25-34, then 35-44.
    assert (reading(wind_mph=34.4).wind_mph, reading(wind_mph=34.5).wind_mph) == (34, 35)
    assert assess(reading(wind_mph=34.5), 0).level is HIGH


def bent(direction: int) -> Track:
    return Track(
        [
            TrackPoint(41 + direction * min(i, 40 - i) * 0.1, -100 + i * 0.2, i * 11.0, i)
            for i in range(41)
        ]
    )


def test_corridor_reuses_checkpoints_and_limits_extra_points():
    tracks = [bent(1), bent(-1)]
    corridor = build_corridor(tracks, road_every_miles=25, max_extra=60)
    road = {
        (round(p.latitude * 10), round(p.longitude * 10))
        for t in tracks
        for p in (t.at_mile(s.mile) for s in place_checkpoints(t.total_miles, 25))
    }
    assert road <= set(corridor.points)
    assert 0 < len(corridor.points) - len(road) <= 60


def test_corridor_covers_the_land_between_routes():
    corridor = build_corridor([bent(1), bent(-1)], road_every_miles=25, max_extra=60)
    # Halfway along, the routes are nearly 280 miles apart.
    for latitude in range(390, 431, 5):
        nearest = min(
            miles_between(latitude / 10, -96, lat / 10, lon / 10) for lat, lon in corridor.points
        )
        assert nearest <= corridor.spacing_miles


def drive(*places: tuple[float, float]) -> Track:
    """Straight lines between places at 60 mph."""
    points = [TrackPoint(*places[0], 0, 0)]
    for latitude, longitude in places[1:]:
        last = points[-1]
        miles = last.mile + miles_between(last.latitude, last.longitude, latitude, longitude)
        points.append(TrackPoint(latitude, longitude, miles, miles * 60))
    return Track(points)


INTERSTATE = drive((41.6, -105), (41.6, -108.1), (41.6, -108.4), (41.6, -112))


def test_a_loop_that_rejoins_the_same_road_is_a_bad_detour():
    # Seen live: 23 miles north on back roads to skip 15 miles of interstate.
    loop = drive((41.6, -105), (41.6, -108.1), (41.95, -108.25), (41.6, -108.4), (41.6, -112))
    assert worst_local_detour(loop, INTERSTATE) > 3


def test_a_dead_end_is_the_worst_detour():
    dead_end = drive((41.6, -105), (41.6, -108.1), (41.95, -108.1), (41.6, -108.1), (41.6, -112))
    assert worst_local_detour(dead_end, INTERSTATE) > 100


def test_a_genuine_alternative_is_a_fair_detour():
    southern = drive((41.6, -105), (40.5, -106), (40.5, -111), (41.6, -112))
    assert 1.05 < worst_local_detour(southern, INTERSTATE) < 1.5
    assert worst_local_detour(INTERSTATE, INTERSTATE) == 1


def on_road(low=100.0, unknown=0.0, seconds=3600.0, **miles):
    """Totals for one route, such as on_road(severe=12, high=30)."""
    levels = {"moderate": MODERATE, "high": HIGH, "severe": SEVERE, "no_travel": NO_TRAVEL}
    spans = [(low, LOW), (unknown, None)]
    spans += [(length, levels[name]) for name, length in miles.items()]
    return total_risk(seconds, spans)


@pytest.mark.parametrize(
    ("sooner", "later", "worth_it"),
    [
        # A closed road that opens is always worth it, and never the reverse.
        (on_road(no_travel=1), on_road(severe=50), True),
        (on_road(), on_road(no_travel=1), False),
        (on_road(no_travel=50), on_road(no_travel=1), False),
        # Ten miles is the least that counts.
        (on_road(severe=10), on_road(), True),
        (on_road(severe=9), on_road(), False),
        (on_road(high=10), on_road(), True),
        (on_road(high=9), on_road(), False),
        (on_road(severe=4, high=6), on_road(), True),
        # Severe always matters more than High, in both directions.
        (on_road(severe=20), on_road(high=60), True),
        (on_road(high=60), on_road(severe=1), False),
        # A small gain in Severe does not excuse more danger overall.
        (on_road(severe=5), on_road(high=30), False),
        # With equal danger, only a clear drop in average risk counts.
        (on_road(low=60, moderate=40), on_road(), True),
        (on_road(low=80, moderate=20), on_road(), False),
        # Missing weather counts as Severe, so it never looks like an improvement.
        (on_road(high=30), on_road(unknown=30), False),
        (on_road(), on_road(), False),
    ],
)
def test_a_later_departure_must_be_clearly_safer(sooner, later, worth_it):
    assert is_clearly_safer(later, sooner) is worth_it


def test_the_soonest_good_departure_wins():
    planned, soon, latest = on_road(severe=40), on_road(severe=10), on_road(severe=5)
    # Waiting longer for the last five miles is not worth it.
    assert best_departure([planned, planned, soon, latest]) == 2
    assert best_departure([planned, soon, on_road()]) == 2
    assert best_departure([on_road(), on_road()]) == 0
    assert best_departure([on_road(no_travel=5), on_road(no_travel=1)]) == 0


@pytest.mark.parametrize(
    ("planned", "later", "expected"),
    [
        (on_road(severe=13), on_road(), "It avoids 13 miles of Severe conditions."),
        (
            on_road(severe=13, high=25),
            on_road(),
            "It avoids 13 miles of Severe conditions and 25 miles of High risk.",
        ),
        (
            on_road(severe=20),
            on_road(high=5),
            "It avoids 20 miles of Severe conditions, but has 5 miles more of High risk.",
        ),
        (on_road(low=60, moderate=40), on_road(), "It has a clearly lower average risk."),
        (
            on_road(no_travel=5),
            on_road(),
            "Every route has No Travel conditions at your planned time.",
        ),
    ],
)
def test_the_wait_is_explained(planned, later, expected):
    assert explain_wait(planned, later) == expected
