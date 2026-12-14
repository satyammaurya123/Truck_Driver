# Architecture

## Layers

```
frontend (React)  --HTTP-->  api  -->  services  -->  domain
    |                                     |
    v                                     v
OpenFreeMap tiles                     providers (HERE, Open-Meteo)
(browser loads them directly)
```

- **domain**: pure Python rules. Knows nothing about Django, HTTP or providers.
- **services**: plan a trip: call providers through their interfaces, sample checkpoints, use the domain to score and rank.
- **providers**: interfaces plus adapters that turn HERE and Open-Meteo JSON into domain objects, and a weather cache in front of Open-Meteo.
- **core**: the shared `HttpClient`, typed `AppError` classes and the API exception handler.
- **api**: thin DRF views: validate, call one service, serialize. `api/dependencies.py` is the only place that builds the real HERE and Open-Meteo adapters, and puts the weather cache in front of Open-Meteo.

Imports only point right. `test_architecture.py` fails the build if the domain imports anything outside the standard library.

## API

| Endpoint | Job |
| --- | --- |
| `POST /api/trips/plan` | Routes, checkpoints with ETA, weather and risk, a recommendation, and the heatmap (risk per corridor cell for hours 0 to 48 after departure) |
| `GET /api/geocode?q=` | Up to 5 US places for the address fields: label, position and time zone |
| `GET /api/health` | `{"status": "ok"}` as soon as the server runs; calls no provider. The front end calls it when the page opens, to wake the sleeping free server |

Answers are gzipped for browsers that accept it (Django's `GZipMiddleware`). A 10-mile plan is 167 KB of JSON, 34 KB gzipped.

CORS (`django-cors-headers`): only the origins in `CORS_ALLOWED_ORIGINS` may read answers, only under `/api/`, only `GET` and `POST` with `accept` and `content-type` headers.

### Plan request

`POST /api/trips/plan`

```json
{
  "origin": {"lat": 41.8781, "lng": -87.6298, "label": "Chicago, IL"},
  "destination": {"lat": 39.7392, "lng": -104.9903, "label": "Denver, CO"},
  "departure_local": "2026-12-13T06:00",
  "load_weight_lb": 34000,
  "sample_interval_miles": 25
}
```

| Field | Rule |
| --- | --- |
| `origin`, `destination` | `lat` -90 to 90, `lng` -180 to 180. `label` is optional |
| `departure_local` | Local time at the origin, `YYYY-MM-DDTHH:MM`, no time zone. From 15 minutes ago to 7 days ahead |
| `load_weight_lb` | 1 to 60,000 |
| `sample_interval_miles` | 10, 25 or 50. Default 25 |

### Plan answer (shortened)

```json
{
  "time_zone": "America/Chicago",
  "departure_utc": "2026-12-13T12:00:00Z",
  "routes": [
    {
      "id": "route-a",
      "label": "Route A",
      "distance_miles": 1004.7,
      "duration_seconds": 52724,
      "departure_utc": "2026-12-13T12:00:00Z",
      "arrival_utc": "2026-12-14T02:38:44Z",
      "miles_by_level": {"low": 1004.7, "moderate": 0.0, "high": 0.0, "severe": 0.0, "no_travel": 0.0, "unknown": 0.0},
      "average_risk": 1.0,
      "has_no_travel": false,
      "warnings": [],
      "geometry": [[-87.6298, 41.8781], "... [lng, lat] pairs"],
      "checkpoints": [
        {
          "mile": 525.0, "lat": 40.82181, "lng": -96.82487,
          "eta_utc": "2026-12-13T20:04:04Z",
          "risk_level": "low", "deciding_factor": "wind", "missing_factors": [],
          "weather": {"wind_mph": 14.4, "wind_gust_mph": 20.8, "rain_in_per_hr": 0.0, "snow_in_per_hr": 0.0}
        }
      ]
    }
  ],
  "recommended_route_id": "route-a",
  "recommendation_reason": "Risk is tied; Route A is the fastest (14 h 39 min vs 16 h 55 min on Route B).",
  "ranked_route_ids": ["route-a", "route-b", "route-c"],
  "notes": [],
  "heatmap": {
    "start_utc": "2026-12-13T12:00:00Z",
    "hour_count": 49,
    "cell_size_deg": 0.5,
    "levels": ["low", "moderate", "high", "severe", "no_travel", "unknown"],
    "cells": [
      {"lat": 39.25, "lng": -104.25, "hours": [0, 0, 0, "... 49 numbers", 1, 1, 1]}
    ]
  }
}
```

- Times are UTC. The front end shows them with their time zone.
- `weather` is `null` when the forecast has no data for that hour; the checkpoint is then `unknown`.
- `recommended_route_id` is `null` when every route has a No Travel checkpoint. The reason then suggests a later departure.
- `notes` says why there are fewer than 3 routes, or why there is no heatmap.
- `heatmap.cells[].hours[N]` is the risk at departure + N hours, as a position in `levels`. `lat` and `lng` are the cell's center; the square reaches `cell_size_deg / 2` to each side. `heatmap` is `null` when the corridor needs too many cells.

### Address search

`GET /api/geocode?q=Denv` (`q`: 2 to 100 characters) gives up to 5 US places:

```json
{"places": [{"label": "Denver, CO, United States", "lat": 39.74001, "lng": -104.99202, "time_zone": "America/Denver"}]}
```

### Errors

Every error has one shape:

```json
{"error": {"code": "invalid_input", "message": "Ensure this value is less than or equal to 60000.", "field": "load_weight_lb"}}
```

| HTTP | `code` | When |
| --- | --- | --- |
| 400 | `invalid_input` | Bad field (`field` names it, such as `origin.lat`), same origin and destination, departure out of range, a time skipped by daylight saving |
| 400 | `parse_error` | The body is not valid JSON |
| 405 | `method_not_allowed` | Wrong HTTP method |
| 422 | `route_not_found` | HERE has no truck route between the places |
| 502 | `provider_unavailable`, `provider_rejected_request`, `provider_bad_response` | HERE or Open-Meteo failed |
| 503 | `provider_rate_limited` | A provider is busy, even after retries |
| 504 | `provider_timeout` | A provider did not answer in time, even after retries |
| 500 | `internal_error` | A bug. Logged with its traceback; the user sees a short message |

## Services

| Module | Job |
| --- | --- |
| `trip_planner.py` | `TripPlanner.plan()`: time zone, departure window, routes, checkpoints, corridor cells, one weather call set for both, risk, ranking, heatmap |
| `route_options.py` | `RouteOptionsFinder`: HERE's main route and alternatives, plus left and right detours until there are 3 |

### Plan flow

```
PlanTripView -> PlanTripSerializer (validate)
  -> TripPlanner.plan(TripRequest)
       GeocodingProvider.time_zone_at(origin)      -> local_to_utc(departure)
       RouteOptionsFinder.find()                   -> RoutingProvider.truck_routes() x 1 to 3
       sample_route() per route                    -> checkpoints with ETAs
       corridor_grid(route lines)                  -> heatmap cells (or None: too long)
       WeatherProvider.hourly_forecasts(checkpoints + cells)
                                                      window [departure, max(departure + 48 h, arrival)]
         CachedWeatherProvider                     -> cache first; Open-Meteo for missing 0.1-degree cells
       PointForecast.reading_at(ETA) -> RiskEvaluator -> summarize_route -> RouteRanker
       PointForecast.reading_at(departure + N h), N = 0..48 -> RiskEvaluator -> heatmap levels
  <- TripPlan -> TripPlanSerializer (round, [lng, lat], simplify lines, level numbers) -> JSON
```

## Domain modules

| Module | Job |
| --- | --- |
| `enums.py` | `RiskLevel` (Low to No Travel, plus Unknown) and `RiskFactor` (wind, rain, snow, load) |
| `entities.py` | Frozen value objects: `GeoPoint`, `Place`, `Route`, `Checkpoint`, `WeatherReading`, `HourlyWeather`, `PointForecast` (with `reading_at()`), `RiskAssessment`, `CheckpointRisk`, `RouteRiskSummary`, `Recommendation` |
| `hours.py` | `hour_at_or_after()` and `nearest_hour()`: UTC hour marks for reading hourly weather |
| `local_time.py` | `local_to_utc()`: the driver's local departure time to UTC, with daylight saving rules |
| `geo.py` | Haversine distance, interpolation, detour offsets, route overlap, line simplification, distance to a line segment |
| `corridor.py` | `corridor_grid()`: heatmap cells within 25 miles of any route; the finest of 0.25, 0.5 and 1.0 degrees that stays under 250 cells |
| `heatmap.py` | `Heatmap` and `HeatmapCell` values, the 48-hour slider span, `heatmap_moments()` |
| `sampling.py` | `sample_route()`: checkpoints at mile 0, every interval and the destination, with position and ETA |
| `thresholds.py` | Wind, rain and snow thresholds as data |
| `load_rules.py` | Wind-and-load rules as data |
| `risk_evaluator.py` | `RiskEvaluator`: one reading plus load weight gives one level and its deciding factor |
| `route_summary.py` | Checkpoint coverage, miles per level, distance-weighted average risk |
| `ranking.py` | `RouteRanker`: excludes No Travel routes, ranks the rest, writes the reason |

## Providers

| Interface | Adapter | Service used |
| --- | --- | --- |
| `RoutingProvider.truck_routes()` | `HereRoutingProvider` | HERE Routing v8 `/routes` |
| `GeocodingProvider.suggest()` | `HereGeocodingProvider` | HERE Autosuggest v1 |
| `GeocodingProvider.time_zone_at()` | `HereGeocodingProvider` | HERE Reverse Geocode v1 (`show=tz`) |
| `WeatherProvider.hourly_forecasts()` | `OpenMeteoWeatherProvider` | Open-Meteo `/v1/forecast` (hourly) |

Every adapter calls `core.http_client.HttpClient`, which owns timeouts, retries and logging. Adapters convert provider units into domain units: HERE meters, kilograms and local times become miles, pounds and UTC; Open-Meteo is asked for mph and inches and its Unix times become UTC.

### Weather cache

`CachedWeatherProvider` (`providers/cached_weather.py`) is a `WeatherProvider` that wraps `OpenMeteoWeatherProvider`:

| Rule | Value |
| --- | --- |
| Key | The point's latitude and longitude rounded to 0.1 degree (about 7 miles): `forecast:v1:<lat x 10>:<lng x 10>` |
| Value | The cell's hourly weather for 10 days from the current hour, asked at the cell's center, stored as plain numbers |
| Expiry | 1 hour |
| Storage | Django's file cache, `CACHES["weather"]` in `config/settings/base.py`: `backend/.cache/weather` (git-ignored), at most 2,000 entries |
| Open-Meteo | Asked only for the cells the cache does not hold |
| Errors | A cache error is logged and the weather is asked again; it never fails a plan |

Why these values: `DECISIONS.md`, section 11.

## Front end

> **DESIGN: placeholder only.** The final visual design is not applied yet. Style files hold layout only and start with `PLACEHOLDER STYLE`.

```
frontend/src/
├─ main.tsx                 starts React in Strict Mode
├─ vite-env.d.ts            types for import.meta.env (VITE_API_BASE_URL)
├─ app/                     App (root), TripPlannerScreen (holds the plan and the selected route), AppLayout (header, side panel, main), global.css
│  └─ providers/            AppProviders, queryClient (TanStack Query cache and retry rule)
├─ features/
│  ├─ route-map/            the map: routes, checkpoint dots, popups, heatmap squares
│  │  ├─ index.ts           public API: RouteMap
│  │  ├─ components/        RouteMap, MapStatusMessage, RiskLegend
│  │  ├─ hooks/             useMapController, usePlanOnMap, useHeatmapOnMap
│  │  ├─ lib/               MapController, RoutePlanLayer and HeatmapLayer (classes), planFeatures
│  │  │                     and heatmapFeatures (GeoJSON), planLayers (layer specs, filters),
│  │  │                     heatmapLayers (layer spec, color rule per hour), popupContent,
│  │  │                     maplibreSetup, tests
│  │  ├─ config.ts          OpenFreeMap style, US bounds, attributions (Open-Meteo, HERE), drawing sizes
│  │  ├─ palette.ts         PLACEHOLDER colors: risk levels, route lines; heatmap opacity
│  │  └─ types.ts           MapStatus, BaseMapOptions, RouteSelectListener, HourSource
│  ├─ heatmap/              the heatmap's controls: "Show heatmap" and the 0 to 48 hour slider
│  │  ├─ index.ts           public API: HeatmapControls, useHeatmapHour, HeatmapHour (type)
│  │  ├─ components/        HeatmapControls
│  │  ├─ hooks/             useHeatmapHour (one hour per heatmap), useHourValue (for the slider)
│  │  └─ lib/               HeatmapHour (class: the hour outside React state), hourLabel, tests
│  ├─ server-status/        wakes the back end when the page opens, and says so while it starts
│  │  ├─ index.ts           public API: ServerStatusMessage, useServerState, ServerState (type)
│  │  ├─ components/        ServerStatusMessage (one live-region line)
│  │  ├─ hooks/             useServerState (health check, retried for up to 3 minutes)
│  │  ├─ lib/               healthApi, serverState (state, retry rule, text), tests
│  │  └─ config.ts          health check timing
│  └─ trip-planner/         the trip form, the plan and the route summaries
│     ├─ index.ts           public API: TripForm, PlanStatus, RouteSummaries, useTripPlan,
│     │                     useRouteSelection, describeCheckpoint, formatTimeIn, RISK_LABELS,
│     │                     RISK_LEVELS, types
│     ├─ components/        TripForm, PlaceField (address combobox), PlanStatus,
│     │                     RouteSummaries, RouteCard, CheckpointTable
│     ├─ hooks/             useTripForm, useTripPlan, useRouteSelection, usePlaceSearch,
│     │                     useCombobox, useDebouncedValue
│     ├─ lib/               tripForm (checks), localTime, format (text for numbers and times;
│     │                     ETAs and arrivals on the local clock), routeOrder, comboboxState,
│     │                     schemas (Zod), tripApi, fixtures, tests
│     ├─ config.ts          sample intervals, limits mirrored from the back end, search timing
│     └─ types.ts           TripPlan, PlannedRoute, Place, TripRequest (from the schemas)
└─ shared/
   └─ api/                  ApiClient (class), ApiError, config (API_BASE_URL), index (apiClient)
```

Login is not built: the brief does not ask for it.

### API call flow

```
component -> TanStack Query (cache, cancel, retry once on network failure)
  -> features/trip-planner/lib/tripApi.ts  planTrip() / searchPlaces()
     -> shared/api ApiClient.get / post     time limit, fetch, error JSON -> ApiError
          -> Zod schema check               wrong shape -> ApiError "bad_response"
  <- typed data or ApiError
```

Packages beyond React and MapLibre: `@tanstack/react-query` (server data: cache, cancel, retry), `zod` through its small build `zod/mini` (answer checks), `@photostructure/tz-lookup` (the time zone at a checkpoint, found offline, so ETAs show the local clock; 31 KB gzipped), and `@types/geojson` (types only; MapLibre already installs it). Why each: `DECISIONS.md`, sections 14 to 16.

Rules:

- A feature exposes only what `index.ts` exports. Other code imports `@/features/route-map`, never its inner files.
- Features depend one way: `route-map` and `heatmap` import the plan's types and text formats from `@/features/trip-planner`; `trip-planner` imports neither. `route-map` and `heatmap` never import each other: the map reads the hour through its own `HourSource` type. `server-status` imports no feature, only `@/shared/api`. The screen (`app/`) joins them.
- Components render. State lives in hooks. Imperative objects, such as the MapLibre map, live in classes.

### Map flow

```
TripPlannerScreen: plan (useTripPlan), selectedRouteId (useRouteSelection),
                   heatmap hour (useHeatmapHour: a HeatmapHour, not React state), showHeatmap
  -> HeatmapControls, RouteSummaries (side panel)  -> RouteMap (main area)
                                                    useMapController -> MapController.mount(container)
                                                      new maplibregl.Map(OpenFreeMap Liberty, US bounds)
                                                      'load' -> new RoutePlanLayer(map): 2 sources, 4 layers
                                                             -> new HeatmapLayer(map): 1 source, 1 fill
                                                                layer beneath the routes
                                                    usePlanOnMap (effects, no re-render of the map)
                                                      plan changed      -> showPlan -> setData, fitBounds
                                                      selection changed -> selectRoute -> setFilter x4
                                                    useHeatmapOnMap (effects)
                                                      heatmap changed   -> showHeatmap -> setData (once per plan)
                                                      hour (listened)   -> setHeatmapHour -> next frame: setPaintProperty
                                                      showHeatmap       -> setHeatmapVisible -> setLayoutProperty
  slider moved     -> HeatmapHour.set(h) -> HeatmapControls renders (label) + map listener; nothing else renders
  radio in a card  -> selectRoute(id) ------------>  same selectedRouteId
  click on map     <- onRouteSelect(id) <-------------  RoutePlanLayer click: dot -> popup + route; line -> route
```

The map never holds React state, and React never holds the map. A new plan sends its data to MapLibre once; a new selection only changes four layer filters; a new heatmap hour only swaps one color rule, at most once a frame.

## Risk flow

```
WeatherReading + load_weight_lb
   -> RiskEvaluator.evaluate()        -> RiskAssessment (level, deciding factor)
CheckpointRisk list for one route
   -> summarize_route()               -> RouteRiskSummary (miles per level, average)
RouteRiskSummary list for all routes
   -> RouteRanker.recommend()         -> Recommendation (route id or none, reason)
```

## Hosting

The API is on Render's free plan, described in `render.yaml` at the repo root (a Render Blueprint). The web app is on Firebase Hosting's free (Spark) plan, configured in `frontend/firebase.json`. Why: `DECISIONS.md`, section 17.

```
browser --HTTPS--> Firebase Hosting CDN: https://truck-driver-1f209.web.app   (frontend/dist, Brotli)
   |                 /assets/**  Cache-Control: public, max-age=31536000, immutable
   +--HTTPS (fetch, CORS)--> Render proxy --HTTP--> web service "truck-weather-router-api"
                                                     gunicorn (2 sync workers, 60 s timeout)
                                                     -> Django, config.settings.prod
                                                     -> HERE, Open-Meteo
```

| Piece | Where | Note |
| --- | --- | --- |
| WSGI server | `backend/gunicorn.conf.py`, `requirements/prod.txt` | gunicorn 27.0.1, Unix only; locally `runserver` |
| Production settings | `config/settings/prod.py` | `DEBUG` off; host names from `RENDER_EXTERNAL_HOSTNAME` and `DJANGO_ALLOWED_HOSTS`; HTTPS redirect; 3 deploy-check warnings silenced, each with its reason |
| Secrets | Render dashboard (`sync: false`) | `DJANGO_SECRET_KEY`, `HERE_API_KEY`, `CORS_ALLOWED_ORIGINS` (the two Firebase Hosting addresses) |
| API address for the web app | `frontend/.env.production.local` (gitignored) | `VITE_API_BASE_URL`; Vite writes it into the build, so a new address means a new build and deploy |
| Web app hosting | `frontend/firebase.json` | Serves `dist`; year-long cache for `/assets/**`; deployed with `firebase deploy --only hosting --project truck-driver-1f209` |
| Build check | `manage.py check --deploy --fail-level WARNING` | Any new deploy warning fails the build |
| Database | none on Render | No endpoint uses it, so no migrations run |
| Weather cache | `backend/.cache/weather` on the instance's disk | Wiped on every restart and sleep |

## Tests

No test calls the network, and pytest-django blocks database access.

| Where | What |
| --- | --- |
| `backend/apps/trips/tests/unit/` | Domain rules, the sampler, the planner and the route finder, with fake providers (`fakes.py`, `builders.py`). `test_architecture.py` keeps the domain free of Django |
| `backend/apps/trips/tests/integration/` | The HERE and Open-Meteo adapters against recorded answers (`fixtures/`, keys removed), and the API through DRF's test client |
| `backend/core/tests/` | The HTTP client's timeouts and retries, CORS, production settings |
| `frontend/src/**/*.test.ts(x)` | Vitest in Node: pure logic, the map classes against a fake map, components rendered to HTML with `react-dom/server` |

### Re-making the front end's plan fixture

`frontend/src/features/trip-planner/lib/fixtures/tripPlan.json` is a real answer from the back end's serializer, made with fake providers, so the front end's schema test checks the shape the back end really sends. Make it again when the serializer changes. From `backend/` with the virtual environment active, run `python manage.py shell` and paste:

```python
import json
from django.test.utils import setup_test_environment
setup_test_environment()  # allows the "testserver" host, as pytest does
from rest_framework.test import APIClient
from apps.trips.api import views
from apps.trips.tests.integration.test_trips_api import PLAN_URL, VALID_BODY, fake_planner
views.build_trip_planner = fake_planner
answer = APIClient().post(PLAN_URL, VALID_BODY, format="json").json()
with open("../frontend/src/features/trip-planner/lib/fixtures/tripPlan.json", "w") as file:
    json.dump(answer, file, indent=2)
```

Then, from `frontend/`: `npx prettier --write src/features/trip-planner/lib/fixtures`.
