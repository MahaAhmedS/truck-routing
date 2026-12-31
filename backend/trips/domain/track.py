"""A route as points that each know their distance and time from the start."""

import math
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

EARTH_RADIUS_MILES = 3958.8
MIN_DETOUR_MILES = 5


@dataclass(frozen=True, slots=True)
class TrackPoint:
    latitude: float
    longitude: float
    mile: float
    second: float


def miles_between(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    phi_a, phi_b = math.radians(lat_a), math.radians(lat_b)
    half_lat = math.sin((phi_b - phi_a) / 2)
    half_lon = math.sin(math.radians(lon_b - lon_a) / 2)
    h = half_lat**2 + math.cos(phi_a) * math.cos(phi_b) * half_lon**2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


class Track:
    def __init__(self, points: Sequence[TrackPoint]) -> None:
        if len(points) < 2:
            raise ValueError("A track needs at least two points.")
        self.points = tuple(points)
        self._miles = [p.mile for p in points]

    @property
    def total_miles(self) -> float:
        return self.points[-1].mile

    @property
    def total_seconds(self) -> float:
        return self.points[-1].second

    def at_mile(self, mile: float) -> TrackPoint:
        """Interpolate position and time at a distance along the route."""
        mile = min(max(mile, 0.0), self.total_miles)
        after = min(bisect_right(self._miles, mile), len(self.points) - 1)
        a, b = self.points[after - 1], self.points[after]
        span = b.mile - a.mile
        t = (mile - a.mile) / span if span > 0 else 1.0
        return TrackPoint(
            latitude=a.latitude + (b.latitude - a.latitude) * t,
            longitude=a.longitude + (b.longitude - a.longitude) * t,
            mile=mile,
            second=a.second + (b.second - a.second) * t,
        )

    def between(self, start_mile: float, end_mile: float) -> list[TrackPoint]:
        """The part of the route between two distances, with exact end points."""
        first = bisect_right(self._miles, start_mile)
        last = bisect_right(self._miles, end_mile)
        inner = [p for p in self.points[first:last] if p.mile < end_mile]
        return [self.at_mile(start_mile), *inner, self.at_mile(end_mile)]


def simplify(points: Sequence[TrackPoint], tolerance_miles: float = 0.02) -> list[TrackPoint]:
    """Douglas-Peucker. Kept points retain their exact distance and time."""
    if len(points) <= 2:
        return list(points)
    # A flat projection is accurate enough for deciding which points matter.
    miles_per_degree = math.radians(1) * EARTH_RADIUS_MILES
    x_scale = miles_per_degree * math.cos(math.radians(points[0].latitude))
    xy = [(p.longitude * x_scale, p.latitude * miles_per_degree) for p in points]

    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    limit = tolerance_miles**2
    while stack:
        first, last = stack.pop()
        ax, ay = xy[first]
        dx, dy = xy[last][0] - ax, xy[last][1] - ay
        length = dx * dx + dy * dy
        worst, worst_index = limit, 0
        for i in range(first + 1, last):
            px, py = xy[i][0] - ax, xy[i][1] - ay
            t = min(max((px * dx + py * dy) / length, 0.0), 1.0) if length else 0.0
            ex, ey = px - t * dx, py - t * dy
            distance = ex * ex + ey * ey
            if distance > worst:
                worst, worst_index = distance, i
        if worst_index:
            keep.add(worst_index)
            stack += [(first, worst_index), (worst_index, last)]
    return [points[i] for i in sorted(keep)]


def similarity(track: Track, other: Track, samples: int = 60, near_miles: float = 1.0) -> float:
    """Share of `track` that runs within `near_miles` of `other`, from 0 to 1."""
    others = [other.at_mile(other.total_miles * i / 400) for i in range(401)]
    reach = near_miles + other.total_miles / 800  # Half the gap between samples of `other`.
    near = 0
    for i in range(samples):
        p = track.at_mile(track.total_miles * (i + 0.5) / samples)
        if any(
            abs(o.latitude - p.latitude) * 69 <= reach
            and miles_between(p.latitude, p.longitude, o.latitude, o.longitude) <= reach
            for o in others
        ):
            near += 1
    return near / samples


def worst_local_detour(track: Track, best: Track) -> float:
    """The least sensible stretch of a route, compared with the best one.

    Wherever `track` leaves `best` and joins it again, this compares the two drive times between
    those places. 1.3 means that stretch takes 30% longer. A trip up a side road and back takes
    time but gets nowhere, so it scores infinity.
    """
    near_miles = 0.3
    lat_size = near_miles / 69
    lon_size = lat_size / math.cos(math.radians(best.points[0].latitude))

    def cell(point: TrackPoint) -> tuple[int, int]:
        return int(point.latitude // lat_size), int(point.longitude // lon_size)

    best_seconds: dict[tuple[int, int], float] = {}
    for i in range(int(best.total_miles / 0.1) + 1):
        point = best.at_mile(i * 0.1)
        best_seconds.setdefault(cell(point), point.second)

    def seconds_on_best(point: TrackPoint) -> float | None:
        row, col = cell(point)
        # The point's own cell first, then its neighbours.
        for r in (0, -1, 1):
            for c in (0, -1, 1):
                if (row + r, col + c) in best_seconds:
                    return best_seconds[row + r, col + c]
        return None

    worst = 1.0
    left_at = track.points[0]
    left_at_best = 0.0
    steps = max(1, math.ceil(track.total_miles / 0.25))
    for i in range(1, steps + 1):
        point = track.at_mile(track.total_miles * i / steps)
        on_best = best.total_seconds if i == steps else seconds_on_best(point)
        if on_best is None:
            continue
        # Short gaps are ramps and parallel lanes, not detours.
        if point.mile - left_at.mile > MIN_DETOUR_MILES:
            spent = point.second - left_at.second
            needed = on_best - left_at_best
            worst = max(worst, spent / needed if needed > 0 else math.inf)
        left_at, left_at_best = point, on_best
    return worst
