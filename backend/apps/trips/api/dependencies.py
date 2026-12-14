"""Builds services with the real providers. The only place that names HERE and Open-Meteo.

Services see only provider interfaces, so tests replace these functions with
ones that return services built on fakes.
"""

from functools import cache

from django.conf import settings
from django.core.cache import caches

from apps.trips.providers.cached_weather import CachedWeatherProvider
from apps.trips.providers.here.geocoding import HereGeocodingProvider
from apps.trips.providers.here.routing import HereRoutingProvider
from apps.trips.providers.interfaces import GeocodingProvider
from apps.trips.providers.open_meteo.weather import OpenMeteoWeatherProvider
from apps.trips.services.route_options import RouteOptionsFinder
from apps.trips.services.trip_planner import TripPlanner
from core.http_client import HttpClient

# The name of the weather forecasts' cache in settings.CACHES.
WEATHER_CACHE = "weather"


@cache
def _http_client() -> HttpClient:
    # One client per process, so connections to the providers are reused.
    return HttpClient()


def build_geocoder() -> GeocodingProvider:
    return HereGeocodingProvider(_http_client(), settings.HERE_API_KEY)


def build_trip_planner() -> TripPlanner:
    http_client = _http_client()
    return TripPlanner(
        geocoding=HereGeocodingProvider(http_client, settings.HERE_API_KEY),
        # Open-Meteo is asked only for forecasts the cache does not hold.
        weather=CachedWeatherProvider(OpenMeteoWeatherProvider(http_client), caches[WEATHER_CACHE]),
        route_finder=RouteOptionsFinder(HereRoutingProvider(http_client, settings.HERE_API_KEY)),
        empty_truck_weight_lb=settings.EMPTY_TRUCK_WEIGHT_LB,
    )
