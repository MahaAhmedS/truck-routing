from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tzfpy import get_tz

# Bounding box of the contiguous United States.
MIN_LATITUDE, MAX_LATITUDE = 24.4, 49.5
MIN_LONGITUDE, MAX_LONGITUDE = -124.9, -66.9


def in_service_area(latitude: float, longitude: float) -> bool:
    return MIN_LATITUDE <= latitude <= MAX_LATITUDE and MIN_LONGITUDE <= longitude <= MAX_LONGITUDE


def timezone_at(latitude: float, longitude: float) -> str:
    """IANA time zone of a place, looked up offline."""
    name = get_tz(longitude, latitude)
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return "UTC"
    return name
