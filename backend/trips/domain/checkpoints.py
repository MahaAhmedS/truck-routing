from dataclasses import dataclass

INTERVALS_MILES = (10, 25, 50)


@dataclass(frozen=True, slots=True)
class CheckpointSpan:
    """A sample point and the stretch of road it stands for."""

    mile: float
    from_mile: float
    to_mile: float

    @property
    def length_miles(self) -> float:
        return self.to_mile - self.from_mile


def place_checkpoints(total_miles: float, interval_miles: float) -> list[CheckpointSpan]:
    """Put a checkpoint at the origin, every interval, and at the destination.

    Each one covers the road halfway to its neighbours, so the spans add up to the route.
    """
    if total_miles <= 0 or interval_miles <= 0:
        raise ValueError("Distance and interval must be positive.")
    miles = [0.0]
    while miles[-1] + interval_miles < total_miles:
        miles.append(miles[-1] + interval_miles)
    miles.append(total_miles)

    edges = [0.0, *((a + b) / 2 for a, b in zip(miles, miles[1:], strict=False)), total_miles]
    return [CheckpointSpan(m, edges[i], edges[i + 1]) for i, m in enumerate(miles)]
