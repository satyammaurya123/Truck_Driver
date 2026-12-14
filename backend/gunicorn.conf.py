"""Gunicorn settings for the hosted API.

Gunicorn reads this file by itself when it starts in backend/, as Render's start command
(`gunicorn config.wsgi:application`) does. Docs read: https://gunicorn.org/reference/settings/
and https://gunicorn.org/design/
"""

import os

# Render sends requests to port $PORT on 0.0.0.0. Its default port is 10000.
bind = [f"0.0.0.0:{os.environ.get('PORT', '10000')}"]

# Sync workers, one request at a time each, and no threads: httpx's docs do not say that
# one client may be shared by several threads. A plan waits seconds on HERE and
# Open-Meteo, so a second worker answers address searches meanwhile. Each worker is a
# whole Django process, and the free instance has 512 MB. Set here, so Render's
# WEB_CONCURRENCY does not change it.
workers = 2

# A plan takes about 5 seconds, more on the free instance's 0.1 CPU. The browser waits up
# to 60 seconds for a plan (PLAN_TIMEOUT_MS), so a worker gets as long before it is
# restarted.
timeout = 60

# One line per request on stdout, for Render's logs: method, path, status, bytes, time.
# The path leaves out the query string, so addresses typed into the search stay out.
accesslog = "-"
access_log_format = '"%(m)s %(U)s" %(s)s %(B)s %(M)sms'
