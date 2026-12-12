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
- **providers**: interfaces plus adapters that turn HERE and Open-Meteo JSON into domain objects.
- **core**: the shared `HttpClient`, typed `AppError` classes and the API exception handler.
- **api**: thin DRF views: validate, call one service, serialize. `api/dependencies.py` is the only place that builds the real HERE and Open-Meteo adapters.

Imports only point right. `test_architecture.py` fails the build if the domain imports anything outside the standard library.

## API

| Endpoint | Job |
| --- | --- |
| `POST /api/trips/plan` | Routes, checkpoints with ETA, weather and risk, and a recommendation |
| `GET /api/geocode?q=` | Up to 5 US places for the address fields |

Every error has one shape: `{"error": {"code", "message", "field"}}`. Request, response and error codes: see Step 3c in `WALKTHROUGH.md`.

## Services

| Module | Job |
| --- | --- |
| `trip_planner.py` | `TripPlanner.plan()`: time zone, departure window, routes, checkpoints, one weather call set, risk, ranking |
| `route_options.py` | `RouteOptionsFinder`: HERE's main route and alternatives, plus left and right detours until there are 3 |

### Plan flow

```
PlanTripView -> PlanTripSerializer (validate)
  -> TripPlanner.plan(TripRequest)
       GeocodingProvider.time_zone_at(origin)      -> local_to_utc(departure)
       RouteOptionsFinder.find()                   -> RoutingProvider.truck_routes() x 1 to 3
       sample_route() per route                    -> checkpoints with ETAs
       WeatherProvider.hourly_forecasts(all points)
       PointForecast.reading_at(ETA) -> RiskEvaluator -> summarize_route -> RouteRanker
  <- TripPlan -> TripPlanSerializer (round, [lng, lat], simplify lines) -> JSON
```

## Domain modules

| Module | Job |
| --- | --- |
| `enums.py` | `RiskLevel` (Low to No Travel, plus Unknown) and `RiskFactor` (wind, rain, snow, load) |
| `entities.py` | Frozen value objects: `GeoPoint`, `Place`, `Route`, `Checkpoint`, `WeatherReading`, `HourlyWeather`, `PointForecast` (with `reading_at()`), `RiskAssessment`, `CheckpointRisk`, `RouteRiskSummary`, `Recommendation` |
| `hours.py` | `hour_at_or_after()` and `nearest_hour()`: UTC hour marks for reading hourly weather |
| `local_time.py` | `local_to_utc()`: the driver's local departure time to UTC, with daylight saving rules |
| `geo.py` | Haversine distance, interpolation, detour offsets, route overlap, line simplification |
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

## Front end

> **DESIGN: placeholder only. The owner designs the final UI.** Style files hold layout only and start with `PLACEHOLDER STYLE`.

```
frontend/src/
├─ main.tsx                 starts React in Strict Mode
├─ app/                     App (root), AppLayout (header + main), global.css
├─ features/
│  └─ route-map/            the map
│     ├─ index.ts           public API: RouteMap
│     ├─ components/        RouteMap, MapStatusMessage
│     ├─ hooks/             useMapController
│     ├─ lib/               MapController (class), maplibreSetup, tests
│     ├─ config.ts          OpenFreeMap style, US bounds, attributions
│     └─ types.ts           MapStatus, BaseMapOptions
└─ shared/                  ui/, lib/, api/: created with their first file
```

Planned: `features/trip-planner` and `features/heatmap`; `app/providers` (TanStack Query) with the first API call. Login (Phase 6) is an open decision: the PDF does not ask for it.

Rules:

- A feature exposes only what `index.ts` exports. Other code imports `@/features/route-map`, never its inner files.
- Components render. State lives in hooks. Imperative objects, such as the MapLibre map, live in classes.

### Map flow

```
RouteMap
  -> useMapController(containerRef, BASE_MAP_OPTIONS)
       -> MapController.mount(container)
            -> new maplibregl.Map({ style: OpenFreeMap Liberty, bounds: contiguous US })
            <- 'load' event  -> status "ready"   (or 'error' first -> "failed")
       <- useSyncExternalStore re-renders with the new status
  -> MapStatusMessage shows "Loading map…", an error, or nothing
```

## Risk flow

```
WeatherReading + load_weight_lb
   -> RiskEvaluator.evaluate()        -> RiskAssessment (level, deciding factor)
CheckpointRisk list for one route
   -> summarize_route()               -> RouteRiskSummary (miles per level, average)
RouteRiskSummary list for all routes
   -> RouteRanker.recommend()         -> Recommendation (route id or none, reason)
```
