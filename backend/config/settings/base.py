"""Settings shared by every environment. dev.py and prod.py add to these."""

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Local secrets live in backend/.env. Real environment variables (on Render) win.
load_dotenv(BASE_DIR / ".env")


def env_list(name: str, default: str = "") -> list[str]:
    """Read a comma-separated environment variable as a list of non-empty strings."""
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "corsheaders",
    "rest_framework",
    "apps.accounts",
    "apps.trips",
]

# API-only service: no sessions, CSRF, templates or admin.
MIDDLEWARE = [
    # First, so it also adds CORS headers to responses that later middleware returns early.
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Compresses answers for browsers that accept gzip: a 10-mile plan is 167 KB of JSON,
    # 34 KB gzipped. Above CommonMiddleware, which sets Content-Length, so it compresses
    # last. Django adds random bytes to each compressed answer against BREACH attacks;
    # the answers hold no secrets or cookies anyway.
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Set before the first migration: Django cannot easily swap the user model later.
AUTH_USER_MODEL = "accounts.Driver"

# DATABASE_URL lets production move to Postgres without code changes.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CACHES = {
    # Django requires a default cache. Nothing uses it; this is Django's own default.
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    # Weather forecasts, kept 1 hour to stay inside Open-Meteo's free call limits (the
    # owner's decision, 13 Dec 2026; see apps/trips/providers/cached_weather.py). Files,
    # so every server process shares them and no database table is needed.
    "weather": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": str(BASE_DIR / ".cache" / "weather"),
        # Django lists the whole folder before each write, so a small folder keeps
        # writes fast: 425 writes took 0.65 s into an empty folder and 2.7 s at 2,000
        # files (Windows). At the limit Django deletes a random third of the entries.
        "OPTIONS": {"MAX_ENTRIES": 2_000},
    },
}

LANGUAGE_CODE = "en-us"
# The back end stores and computes every time in UTC.
TIME_ZONE = "UTC"
USE_TZ = True

REST_FRAMEWORK = {
    # JSON in and out only: the browsable API would need templates and sessions.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # No login yet: the assessment does not ask for one.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    # Every error leaves as {"error": {"code", "message", "field"}}.
    "EXCEPTION_HANDLER": "core.exception_handler.api_exception_handler",
    # Times leave in UTC, to the second: 2026-12-13T12:00:00Z.
    "DATETIME_FORMAT": "%Y-%m-%dT%H:%M:%SZ",
}

# CORS: the browser lets the front end (another origin) read API responses only when
# the API names that origin. dev.py and prod.py set CORS_ALLOWED_ORIGINS.
# Only /api/ answers cross-origin requests. No cookies are sent, so credentials stay off.
CORS_URLS_REGEX = r"^/api/.*$"
# Only what the API uses. The library's defaults also allow PUT, PATCH, DELETE and
# authorization headers, which no endpoint takes.
CORS_ALLOW_METHODS = ("GET", "POST", "OPTIONS")
CORS_ALLOW_HEADERS = ("accept", "content-type")

# HERE routing and geocoding. Never sent to the front end.
HERE_API_KEY = os.environ.get("HERE_API_KEY", "")

# HERE routes by the whole truck's weight; the driver enters only the load.
# An assumed empty tractor-trailer weight is added to it.
EMPTY_TRUCK_WEIGHT_LB = 35_000

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        # httpx logs full request URLs at INFO, and HERE keys travel in the URL.
        # WARNING keeps keys out of the logs.
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
