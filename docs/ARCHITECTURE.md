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
| `GET /api/health` | `{"status": "ok"}` as soon as the server runs; calls no provider. The front end calls it when the page opens, to wake the sleeping free server (Step 7a) |

Every error has one shape: `{"error": {"code", "message", "field"}}`. Request, response and error codes: see Step 3c in `WALKTHROUGH.md`.

Answers are gzipped for browsers that accept it (Django's `GZipMiddleware`, Step 7a). A 10-mile plan is 167 KB of JSON, 34 KB gzipped.

CORS (`django-cors-headers`): only the origins in `CORS_ALLOWED_ORIGINS` may read answers, only under `/api/`, only `GET` and `POST` with `accept` and `content-type` headers. See Step 4a.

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

The decisions and measurements are in Step 5e of `WALKTHROUGH.md`.

## Front end

> **DESIGN: placeholder only. The owner designs the final UI.** Style files hold layout only and start with `PLACEHOLDER STYLE`.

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
│     ├─ lib/               tripForm (checks), localTime, format (text for numbers and times),
│     │                     routeOrder, comboboxState, schemas (Zod), tripApi, fixtures, tests
│     ├─ config.ts          sample intervals, limits mirrored from the back end, search timing
│     └─ types.ts           TripPlan, PlannedRoute, Place, TripRequest (from the schemas)
└─ shared/
   └─ api/                  ApiClient (class), ApiError, config (API_BASE_URL), index (apiClient)
```

Login is not built: the brief does not ask for it (the owner's decision, Phase 5).

### API call flow

```
component -> TanStack Query (cache, cancel, retry once on network failure)
  -> features/trip-planner/lib/tripApi.ts  planTrip() / searchPlaces()
     -> shared/api ApiClient.get / post     time limit, fetch, error JSON -> ApiError
          -> Zod schema check               wrong shape -> ApiError "bad_response"
  <- typed data or ApiError
```

Packages added in Phase 4: `@tanstack/react-query` (server data: cache, cancel, retry), `zod` through its small build `zod/mini` (answer checks), and `@types/geojson` (types only; MapLibre already installed it, Step 4c).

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

The API is on Render's free plan, described in `render.yaml` at the repo root (a Render Blueprint). The web app is on Firebase Hosting's free (Spark) plan, configured in `frontend/firebase.json`. See Phase 7 in `WALKTHROUGH.md`.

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
