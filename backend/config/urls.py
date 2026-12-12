"""Root URL configuration. Every endpoint lives under /api/."""

from django.urls import URLPattern, URLResolver, include, path

urlpatterns: list[URLPattern | URLResolver] = [
    path("api/", include("apps.trips.api.urls")),
]
