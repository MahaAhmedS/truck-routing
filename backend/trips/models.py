import uuid
from datetime import timedelta

from django.db import models
from django.utils import timezone

from .domain.track import Track, TrackPoint

TRIP_LIFETIME = timedelta(hours=24)


def default_expiry():
    return timezone.now() + TRIP_LIFETIME


class Trip(models.Model):
    """What the driver asked for. The random ID is the only thing that grants access."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    origin_label = models.CharField(max_length=200)
    origin_latitude = models.FloatField()
    origin_longitude = models.FloatField()
    origin_timezone = models.CharField(max_length=64)
    destination_label = models.CharField(max_length=200)
    destination_latitude = models.FloatField()
    destination_longitude = models.FloatField()
    destination_timezone = models.CharField(max_length=64)
    departure_at = models.DateTimeField()
    load_weight_lb = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=default_expiry, db_index=True)

    def __str__(self) -> str:
        return f"{self.origin_label} to {self.destination_label}"


class RouteOption(models.Model):
    """One route for a trip. Weather and risk are calculated on request, never stored."""

    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="routes")
    position = models.PositiveSmallIntegerField()
    # [latitude, longitude, mile, second] for each point, in driving order.
    path = models.JSONField()

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "position"], name="unique_route_position")
        ]

    def __str__(self) -> str:
        return f"Route {self.position + 1} of {self.trip_id}"

    @staticmethod
    def path_from(track: Track) -> list[list[float]]:
        return [
            [round(p.latitude, 5), round(p.longitude, 5), round(p.mile, 3), round(p.second, 1)]
            for p in track.points
        ]

    @property
    def track(self) -> Track:
        return Track([TrackPoint(*values) for values in self.path])
