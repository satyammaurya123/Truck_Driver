"""Production settings (Render). Every secret must come from the environment."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import env_list

DEBUG = False

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set in production.")

# Render sets RENDER_EXTERNAL_HOSTNAME to the service's onrender.com host name, at build
# and at run time. DJANGO_ALLOWED_HOSTS adds others, such as a custom domain.
ALLOWED_HOSTS = [*env_list("DJANGO_ALLOWED_HOSTS"), *env_list("RENDER_EXTERNAL_HOSTNAME")]
# With no host name, Django refuses every request, so fail at startup instead.
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be set outside Render.")

# The hosted front end's addresses on Firebase Hosting, comma-separated, such as
# https://<project-id>.web.app,https://<project-id>.firebaseapp.com (no trailing slash).
# Without it the browser blocks every API response, so fail at startup instead.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
if not CORS_ALLOWED_ORIGINS:
    raise ImproperlyConfigured("CORS_ALLOWED_ORIGINS must be set in production.")

# Render ends HTTPS at its proxy and forwards plain HTTP with this header.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# A request that reached the proxy over plain HTTP is redirected to HTTPS.
SECURE_SSL_REDIRECT = True

# Warnings from `manage.py check --deploy` that do not apply to this API. Render's build
# runs that check and fails on any other warning.
SILENCED_SYSTEM_CHECKS = [
    # X-Frame-Options stops other sites from framing HTML pages. The API answers JSON only.
    "security.W002",
    # CSRF protection guards cookies and sessions. The API has neither: there is no login.
    "security.W003",
    # HSTS makes a browser use HTTPS for later visits to a host. Nobody opens the API's
    # address in a browser: the front end calls its https:// address. Django warns that
    # HSTS set carelessly is hard to undo.
    "security.W004",
]
