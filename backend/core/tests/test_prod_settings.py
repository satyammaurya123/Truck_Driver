"""Production settings: the host names Django accepts, and the rules it starts with.

Each test imports config.settings.prod afresh with its own environment. Every variable
the module reads is set, so backend/.env never decides a result.
"""

import importlib
import sys
from types import ModuleType

import pytest
from django.core.exceptions import ImproperlyConfigured

PROD_SETTINGS = "config.settings.prod"
RENDER_HOST = "truck-weather-router-api.onrender.com"


def load_prod_settings(monkeypatch: pytest.MonkeyPatch, **env: str) -> ModuleType:
    defaults = {
        "DJANGO_SECRET_KEY": "s" * 50,
        "CORS_ALLOWED_ORIGINS": "https://truck-weather-router.onrender.com",
        "DJANGO_ALLOWED_HOSTS": "",
        "RENDER_EXTERNAL_HOSTNAME": RENDER_HOST,
    }
    for name, value in {**defaults, **env}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delitem(sys.modules, PROD_SETTINGS, raising=False)
    return importlib.import_module(PROD_SETTINGS)


def test_debug_is_off_and_https_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load_prod_settings(monkeypatch)

    assert settings.DEBUG is False
    assert settings.SECURE_SSL_REDIRECT is True
    assert settings.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")


def test_render_host_name_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load_prod_settings(monkeypatch)

    assert settings.ALLOWED_HOSTS == [RENDER_HOST]


def test_more_host_names_come_from_django_allowed_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load_prod_settings(
        monkeypatch, DJANGO_ALLOWED_HOSTS="trucks.example.com, www.trucks.example.com"
    )

    assert settings.ALLOWED_HOSTS == ["trucks.example.com", "www.trucks.example.com", RENDER_HOST]


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY must be set"),
        ("RENDER_EXTERNAL_HOSTNAME", "DJANGO_ALLOWED_HOSTS must be set"),
        ("CORS_ALLOWED_ORIGINS", "CORS_ALLOWED_ORIGINS must be set"),
    ],
)
def test_a_missing_setting_stops_the_start(
    monkeypatch: pytest.MonkeyPatch, name: str, message: str
) -> None:
    with pytest.raises(ImproperlyConfigured, match=message):
        load_prod_settings(monkeypatch, **{name: ""})
