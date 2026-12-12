"""Helpers shared by the HERE adapters."""

from apps.trips.domain.entities import GeoPoint


def format_point(point: GeoPoint) -> str:
    """HERE's "lat,lng" coordinate format."""
    return f"{point.lat},{point.lng}"
