"""The forecast points that cover the area around a trip's routes."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .checkpoints import place_checkpoints
from .track import Track, miles_between

CORRIDOR_MILES = 30.0
SAMPLE_EVERY_MILES = 8.0
MILES_PER_DEGREE = 69.0


# Latitude and longitude in tenths of a degree, matching the weather cells.
Cell = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Corridor:
    points: tuple[Cell, ...]
    spacing_miles: float  # The widest gap between points away from the road.


def build_corridor(tracks: Sequence[Track], road_every_miles: float, max_extra: int) -> Corridor:
    """Cover the roads closely and the land beside them sparsely.

    Road points match the checkpoints at that interval, so their forecasts are already known.
    Only the extra points cost new lookups, and there are at most `max_extra` of them.
    """
    road = {
        (round(p.latitude * 10), round(p.longitude * 10))
        for track in tracks
        for span in place_checkpoints(track.total_miles, road_every_miles)
        for p in [track.at_mile(span.mile)]
    }
    samples = [
        track.at_mile(track.total_miles * i / count)
        for track in tracks
        for count in [max(1, math.ceil(track.total_miles / SAMPLE_EVERY_MILES))]
        for i in range(count + 1)
    ]
    places = [(p.latitude, p.longitude) for p in samples]
    lat_step = 1
    while True:
        # A degree of longitude is shorter than one of latitude, so take wider steps.
        lon_step = max(1, round(lat_step * 1.3))
        spacing = lat_step / 10 * MILES_PER_DEGREE
        cells = _fill_holes(_cells_near(places, lat_step, lon_step))
        grid = {(row * lat_step, col * lon_step) for row, col in cells}
        extra = {point for point in grid if not _is_near_any(point, road, spacing / 2)}
        if len(extra) <= max_extra:
            return Corridor(tuple(sorted(road | extra)), spacing)
        lat_step += 1


def _is_near_any(point: Cell, others: set[Cell], miles: float) -> bool:
    latitude, longitude = point[0] / 10, point[1] / 10
    return any(
        abs(lat / 10 - latitude) * MILES_PER_DEGREE <= miles
        and miles_between(latitude, longitude, lat / 10, lon / 10) <= miles
        for lat, lon in others
    )


def _cells_near(
    places: Sequence[tuple[float, float]], lat_step: int, lon_step: int
) -> set[tuple[int, int]]:
    lat_degrees, lon_degrees = lat_step / 10, lon_step / 10
    found: set[tuple[int, int]] = set()
    for latitude, longitude in places:
        lon_miles = MILES_PER_DEGREE * math.cos(math.radians(latitude))
        # Always reach the four grid points around the road, or there is nothing to blend.
        reach = max(
            CORRIDOR_MILES, math.hypot(lat_degrees * MILES_PER_DEGREE, lon_degrees * lon_miles)
        )
        lat_reach, lon_reach = reach / MILES_PER_DEGREE, reach / lon_miles
        for row in _steps(latitude, lat_reach, lat_degrees):
            for col in _steps(longitude, lon_reach, lon_degrees):
                if (row, col) not in found and miles_between(
                    latitude, longitude, row * lat_degrees, col * lon_degrees
                ) <= reach:
                    found.add((row, col))
    return found


def _fill_holes(cells: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """Add cells that the routes enclose. A blank patch there would look like safe weather."""
    rows = [row for row, _ in cells]
    cols = [col for _, col in cells]
    top, bottom, left, right = min(rows) - 1, max(rows) + 1, min(cols) - 1, max(cols) + 1
    outside = {(top, left)}
    stack = [(top, left)]
    while stack:
        row, col = stack.pop()
        for near in ((row + 1, col), (row - 1, col), (row, col + 1), (row, col - 1)):
            inside_box = top <= near[0] <= bottom and left <= near[1] <= right
            if inside_box and near not in cells and near not in outside:
                outside.add(near)
                stack.append(near)
    return {
        (row, col)
        for row in range(top, bottom + 1)
        for col in range(left, right + 1)
        if (row, col) not in outside
    }


def _steps(center: float, reach: float, step: float) -> range:
    return range(math.ceil((center - reach) / step), math.floor((center + reach) / step) + 1)
