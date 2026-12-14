# Walkthrough

What each phase built, why, and how to check it. Written in simple English.

---

## Phase 1: Skeleton and domain rules

### What was built

- A Django project in `backend/` that starts and passes `manage.py check`.
- The `Driver` user model, created now because Django cannot easily swap the user model after the first migration.
- The domain layer: pure Python code that scores weather risk and ranks routes.
- 100 unit tests, Ruff lint and format, mypy in strict mode, and a GitHub Actions CI file.

### How the rules flow through the classes

1. A `WeatherReading` holds wind, gusts, rain and snow for one place and hour. A value is `None` when the provider gave nothing.
2. `RiskEvaluator.evaluate(reading, load_weight_lb)`:
   - looks up the level for wind, rain and snow in the threshold tables (`thresholds.py`);
   - checks the load rules (`load_rules.py`), which need the wind speed;
   - takes the worst level and remembers which factor decided it.
3. The sampler (Phase 3) will put checkpoints along each route. Each becomes a `CheckpointRisk` (mile and level).
4. `summarize_route()` gives each checkpoint the road halfway to its neighbors, adds up miles per level and works out the distance-weighted average risk.
5. `RouteRanker.recommend()` drops routes with any No Travel checkpoint, sorts the rest, and writes a reason naming the criterion that decided and its numbers.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Thresholds and load rules are data (frozen dataclasses), not `if` chains | One place to read and change every number | A little indirection when reading the code |
| A level starts at its threshold (`>=`), except rain and snow No Travel (`>`) | The brief gives shared edges to the higher level, and says "> 1.00" and "> 3.0" | Rain of exactly 1.00 in/hr is Severe, not No Travel |
| Values are rounded to 6 decimals before comparing | `0.01 + 0.09` is `0.0999...` in floating point and would drop a level | None in practice: readings have at most 3 decimals |
| One `LoadRule` class, no interface | All three rules have the same shape; an interface would have no second user | If a different kind of rule appears, an interface is added then |
| Missing data gives Unknown, never Low | A gap could hide bad weather | Unknown, unless known data already says No Travel, since nothing is worse |
| Ties for the deciding factor go wind, rain, snow, load | The answer is the same on every run | None |
| No Travel is checked per checkpoint, not per mile | A No Travel point must always exclude the route | None |
| Average risk leaves out Unknown miles | Unknown has no score in the brief | Shown separately as Unknown miles |
| Tolerance uses fixed buckets (`floor(miles / tolerance)`) | "Within X miles" comparisons are not transitive and can break sorting | 4.9 and 5.1 land in different 5-mile buckets |
| With no tolerance, miles are compared to 0.01 mile | Float noise should not decide a ranking | None |
| `DATABASE_URL` setting | Production can move to Postgres with no code change | One small extra package (`dj-database-url`) |
| Django 5.2 LTS | Long-term support until April 2028 | Not the newest version (6.1) |

### Files

- Root: `.gitignore`, `.gitattributes`, `.env.example`, `CLAUDE.md`, `README.md`, `.github/workflows/ci.yml`
- Docs: `docs/ARCHITECTURE.md`, `docs/WALKTHROUGH.md`
- Back end setup: `backend/pyproject.toml`, `backend/manage.py`, `backend/requirements/{base,dev}.txt`, `backend/config/` (settings `base`, `dev`, `prod`, plus `urls`, `wsgi`)
- Accounts: `backend/apps/accounts/` (`apps.py`, `models.py`, `migrations/0001_initial.py`)
- Domain: `backend/apps/trips/domain/` (`enums`, `entities`, `thresholds`, `load_rules`, `risk_evaluator`, `route_summary`, `ranking`)
- Tests: `backend/apps/trips/tests/unit/` (`test_thresholds`, `test_load_rules`, `test_risk_evaluator`, `test_route_summary`, `test_ranking`, `test_architecture`)

### How to run and verify

From `backend/` with the virtual environment active:

```bash
ruff check .
ruff format --check .
mypy
python manage.py check
pytest            # expect 100 passed
```

### Not verified yet

- The CI workflow has not run on GitHub: the repository has not been pushed.
- No migration has been applied to any database.
- The Phase 3 sampler will produce real checkpoint miles; until then they come only from tests.

---

## Step 2a: HERE integration (routing and address search)

### What was built

- `core/http_client.py`: one `HttpClient` for every provider. It sets a 10-second timeout, retries 429, 5xx and timeouts up to 3 times (0.5 s, then 1 s, or the provider's `Retry-After`), and turns failures into typed errors.
- `core/errors.py`: typed errors such as `ProviderTimeoutError` and `ProviderRequestError`, each with a code, a user-safe message and an HTTP status.
- `providers/interfaces.py`: `RoutingProvider` and `GeocodingProvider`, the abstract interfaces services will use.
- `providers/here/routing.py`: asks HERE for truck routes and returns domain `Route` objects.
- `providers/here/geocoding.py`: address suggestions while typing, and the time zone at a point.
- New domain values: `GeoPoint`, `Place`, `Route`, `RouteSegment`, `RouteNotice`.
- 29 new tests that run the adapters against real recorded HERE responses, with no network.

### Request flow

```
service (later) -> HereRoutingProvider.truck_routes(TruckRouteRequest)
                -> HttpClient.get_json(...)  timeout, retry, safe log
                -> HERE /v8/routes
                <- JSON -> _parse_route(): decode polyline, meters -> miles, local time -> UTC
                <- list[Route]
```

### What the real HERE responses taught us

8 real calls were made with the owner's key while building this step. The key was never printed or saved.

| Finding | Decision |
| --- | --- |
| Chicago to Denver with `alternatives=2` returned only 2 routes | Detour waypoints (`via`) are needed to reach 3; the adapter supports them |
| `spans=length,duration` returned 1 span for the whole route | Added `maxSpeed`, which splits at speed-limit changes: 28 and 85 spans. ETAs are interpolated inside each span |
| Geocode for "Denv" returned "Dent, MN" | Search uses Autosuggest, which returned Denver |
| Autosuggest needs `at` when `in=countryCode:USA` is used | Sends the middle of the contiguous US as `at` |
| Reverse geocode with `show=tz` gives the time zone | Used to resolve the origin's time zone; no extra library |
| Section times are local with an offset (`19:38:44-07:00`) | Converted to UTC in the adapter |
| `via` with `passThrough=true` returns one section | The parser still joins several sections, without repeating the shared point |

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Abstract interfaces plus adapters | Services and tests never depend on HERE; a fake replaces it in tests | One extra file |
| `httpx` | Typed, built-in timeouts, `MockTransport` for tests without the network | One more dependency |
| Query parameters are a list of pairs | HERE takes several `via` values | None |
| httpx and httpcore log only at WARNING | httpx logs full URLs at INFO, and the HERE key travels in the URL | Less HTTP detail in logs; our own log line covers it |
| Gross weight = load + empty truck, sent in kg | HERE asks for kilograms; the deprecated `truck[...]` names are avoided | The 35,000 lb empty weight is an assumption |
| 4xx is not retried | A bad key or bad parameter will not fix itself | None |

### Test it yourself in Postman

1. Create an environment, add a variable `HERE_API_KEY`, set its type to **secret**, and paste the key. Never put the key in a collection or a screenshot.
2. **Truck route**: `GET https://router.hereapi.com/v8/routes` with these query parameters:

   | Key | Value |
   | --- | --- |
   | transportMode | truck |
   | origin | 41.8781,-87.6298 |
   | destination | 39.7392,-104.9903 |
   | alternatives | 2 |
   | departureTime | 2026-12-13T06:00:00-06:00 |
   | return | polyline,summary |
   | spans | length,duration,maxSpeed |
   | vehicle[grossWeight] | 31298 |
   | apiKey | {{HERE_API_KEY}} |

   Look at `routes[].sections[].summary.length` (meters), `summary.duration` (seconds), `departure.time` and `arrival.time`, and `spans`.
3. **Address search**: `GET https://autosuggest.search.hereapi.com/v1/autosuggest` with `q=Denv`, `at=39.8283,-98.5795`, `in=countryCode:USA`, `limit=5`, `show=tz`, `apiKey={{HERE_API_KEY}}`. Look at `items[].position.lat`, `position.lng` and `timeZone.name`.
4. **Time zone**: `GET https://revgeocode.search.hereapi.com/v1/revgeocode` with `at=41.8781,-87.6298`, `limit=1`, `show=tz`, `apiKey={{HERE_API_KEY}}`.

### How to run and verify

From `backend/`: `ruff check .`, `mypy`, `pytest` (expect 129 passed).

### Not verified yet

- Detours that produce a third route: the planner that picks detour points is not built yet.
- The adapters are not called by any API endpoint yet. That comes with the trip planner.

---

## Step 2b: Open-Meteo integration (weather)

### What was built

- `providers/interfaces.py`: a `WeatherProvider` interface and a `ForecastRequest` value (points, start and end time). The request refuses times without a time zone and an end before the start.
- `providers/open_meteo/weather.py`: `OpenMeteoWeatherProvider` asks Open-Meteo for hourly wind, gusts, rain, showers and snowfall, and returns one `PointForecast` per point.
- New domain values: `HourlyWeather` (one hour) and `PointForecast` (all hours at one point). `PointForecast.reading_at(moment)` returns the weather a truck meets at a moment (see the hour rule below).
- `domain/hours.py`: `hour_at_or_after()` and `nearest_hour()`, the UTC hour marks that the hour rule uses.
- 33 new tests: 19 run the adapter against a real recorded reply, and 14 check `reading_at`.
- Open-Meteo needs no key and no sign-in. Nothing was added to `.env`.

### Request flow

```
service (later) -> OpenMeteoWeatherProvider.hourly_forecasts(ForecastRequest)
                -> splits points into groups of 50
                -> HttpClient.get_json(...)  one request per group
                -> Open-Meteo /v1/forecast
                <- JSON -> check units, check order, Unix time -> UTC, rain + showers
                <- list[PointForecast], same order as the points
```

### The hour rule (important for the interview)

Open-Meteo labels each hour by its **end**:

- `rain`, `showers` and `snowfall` at 13:00 are the totals from 12:00 to 13:00.
- `wind_gusts_10m` at 13:00 is the strongest gust from 12:00 to 13:00.
- `wind_speed_10m` at 13:00 is the wind at 13:00, one instant.

So `reading_at()` reads two hours. For a truck that reaches a checkpoint at 14:20:

| Value | Rule | Reads |
| --- | --- | --- |
| Rain, snow, gusts | The hour that contains the arrival: the first reading at or after it | 15:00 |
| Wind | The nearest hour mark. Exactly halfway, such as 14:30, goes to the later one | 14:00 |

At 14:40 both come from 15:00. If a needed hour is missing, `reading_at()` returns `None` (Unknown risk). It never falls back to another hour.

The adapter asks Open-Meteo for exactly the hours this needs:

- `start_hour` is the hour nearest the start, for wind.
- `end_hour` is the hour that covers the end, for rain.
- A trip from 12:20 to 14:20 asks for 12:00 to 15:00.

Hour marks are worked out in UTC (`domain/hours.py`), so a time zone with a half-hour offset, such as India's, still lands on whole hours.

> **Correction:** the first version read wind from the covering hour too. The brief says "Wind reads the nearest hour", so wind now uses the nearest hour mark. The recorded fixture did not change.

### What the real Open-Meteo responses taught us

3 real calls were made: 2 to check the behavior, and 1 recorded through the adapter itself as the test fixture.

| Finding | Decision |
| --- | --- |
| With `precipitation_unit=inch`, snowfall also comes back in inches (`"snowfall": "inch"`) | No conversion needed. The adapter checks `hourly_units` and rejects any other unit |
| `start_hour=12:00`, `end_hour=15:00` returned 4 hours | Both ends are included |
| `start_hour` and `end_hour` are read in GMT | The adapter sends `timezone=GMT` and UTC hours |
| 3 points returned a list of 3, in request order. The 2nd and 3rd have `location_id` 1 and 2; the 1st has none | Results are matched by position, and `location_id` is checked so a mix-up is caught |
| 1 point returns a single object, not a list | The adapter handles both shapes |
| The returned latitude and longitude are the weather grid cell's center (41.8795 instead of 41.8781) | The adapter keeps the point we asked for |
| No value was `null` in the real data | A `null` becomes `None` (Unknown risk), so a gap never looks like calm weather |

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Ask Open-Meteo for mph and inches | The brief's thresholds are in mph and inches; no conversion code | None |
| Reject a reply whose units differ | A unit mix-up would score risk wrongly | If Open-Meteo renames a unit, every call fails until the code is updated |
| Rain = `rain` + `showers` | Open-Meteo splits rain from large weather systems and showers from storm clouds; a driver feels both | `precipitation` was not used, because it also counts snow as water |
| If `rain` or `showers` is missing, the total is `None` | Using only the known part could understate rain | One missing value makes that hour's rain Unknown |
| Request only the trip's hours (`start_hour`, `end_hour`) instead of 10 days | Smaller replies and faster parsing | None |
| 50 points per request | Open-Meteo documents no limit; 50 points keep the URL near 1 KB | More requests for very long routes |
| Coordinates sent with 4 decimals (about 11 m) | The weather grid is kilometers wide, so more digits change nothing | None |
| `reading_at()` and `domain/hours.py` live in the domain | They are pure time rules, tested without the network | None |
| Wind from the nearest hour, the rest from the covering hour | Wind is a value at one instant; rain, snow and gusts are totals or maximums over the hour before | One checkpoint reads two hours of data |

### Limits and terms

- Free API: 600 calls per minute, 5,000 per hour, 10,000 per day, counted per IP address.
- More than 10 variables, or more than 2 weeks of data for one location, counts as several calls. This app uses 5 variables and at most a few days.
- Free use is non-commercial only. Commercial use needs a paid plan and an API key.
- The data is CC BY 4.0, so the map must credit Open-Meteo. This is planned for the map phase.
- A 429 (too many requests) is retried with backoff by `HttpClient`. If it keeps failing, the user sees a 503 "rate limited" error.

### Test it yourself in Postman or a browser

No key or environment is needed. `GET https://api.open-meteo.com/v1/forecast` with:

| Key | Value |
| --- | --- |
| latitude | 41.8781,39.7392 |
| longitude | -87.6298,-104.9903 |
| hourly | wind_speed_10m,wind_gusts_10m,rain,showers,snowfall |
| wind_speed_unit | mph |
| precipitation_unit | inch |
| timeformat | unixtime |
| timezone | GMT |
| start_hour | (tomorrow's date)T12:00 |
| end_hour | (tomorrow's date)T15:00 |

Look at:

- `hourly_units`: mph and inch;
- `hourly.time`: Unix seconds; 4 values for 12:00 to 15:00;
- the `hourly` arrays: one value per hour;
- `location_id` on the second location.

Try a misspelled variable such as `hourly=tempeture_2m` (the example in Open-Meteo's docs). It returns HTTP 400 with `{"error": true, "reason": "..."}`.

### How to run and verify

From `backend/`: `ruff check .`, `mypy`, `pytest` (expect 162 passed).

### Not verified yet

- How Open-Meteo marks a missing value. No real reply had one; `null` is assumed and handled.
- Whether each point in a multi-point request counts as a separate call for the rate limit. Open-Meteo does not document it.
- Render's free tier shares IP addresses, and Open-Meteo limits per IP. Another app on the same IP could use up the limit.
- A window past Open-Meteo's 16-day range should return HTTP 400. That was not tried live. The trip planner will limit departure times.
- No cache yet, and no API endpoint calls the adapter yet. Both come with the trip planner.

---

## Step 2c: Front-end skeleton and OpenFreeMap base map

> **DESIGN: placeholder only. The owner designs the final UI.** The current look is plain on purpose. Style files hold layout only and start with `PLACEHOLDER STYLE`. `CLAUDE.md` records this rule.

### What was built

- `frontend/`: React 19, TypeScript in strict mode and Vite 8, with ESLint (type-aware), Prettier and Vitest.
- `features/route-map/`: a full-screen map of the contiguous US. It uses OpenFreeMap's Liberty style through MapLibre GL.
- `MapController`: a class that owns the MapLibre map. It creates the map, tracks its status (`loading`, `ready`, `failed`) and removes it.
- `useMapController`: a hook that connects the class to React.
- `MapStatusMessage`: shows "Loading map…" or an error, and nothing once the map is ready.
- Credits:
  - OpenFreeMap, OpenMapTiles and OpenStreetMap appear automatically, from the tile source.
  - "Weather data by Open-Meteo.com" is added, as Open-Meteo's licence asks.
- 8 tests for `MapController`. MapLibre is replaced by a fake, so no browser or WebGL is needed.
- CI: a `frontend` job that runs lint, format check, type check, tests and build.
- OpenFreeMap needs no key, no account and no `.env` entry.

### Folder structure

The structure from the master prompt, with one rule added: a folder is created with its first file. Empty folders would only show plans, not code.

```
src/
├─ main.tsx              starts React
├─ app/                  App, AppLayout, global.css
├─ features/route-map/   index.ts (public API), components/, hooks/, lib/, config.ts, types.ts
└─ shared/               created with its first shared file
```

- Other code imports a feature only through its `index.ts` (`@/features/route-map`). The feature's inside can change without breaking callers.
- `@/` means `src/`. It is set in both `tsconfig.app.json` (for TypeScript) and `vite.config.ts` (for the bundler).

### Where object-oriented code is used, and why

`MapController` is a class because the map is a long-lived, mutable object that draws with WebGL outside React. React state is for values React renders, not for objects like this.

- The class **encapsulates** the map: no component touches MapLibre directly.
- React reads the status through `subscribe` and `getStatus`, the pair `useSyncExternalStore` expects. This is React's built-in way to read state that lives outside React.
- Later, routes and the heatmap will be drawn through methods on this class. A slider move then changes map data directly, with no React re-render. The brief asks for this, for smoothness.
- Components stay functions, because that is how React works today. Classes are used only where they fit.

### Request flow

```
Browser opens the page
  -> RouteMap renders an empty <div> and calls useMapController
  -> MapController.mount(div)
       -> new maplibregl.Map({ style: https://tiles.openfreemap.org/styles/liberty, bounds: US })
       -> the browser downloads the style, then vector tiles, straight from OpenFreeMap
  <- 'load' event -> status "ready" -> the loading message disappears
  <- 'error' before 'load' -> status "failed" -> "The map could not load…"
```

The map tiles do not pass through our back end: they come from OpenFreeMap's servers.

### What the real setup taught us

| Finding | Decision |
| --- | --- |
| `typescript-eslint` supports TypeScript below 6.1, and the latest is 7.0 | TypeScript 6.0.3, so type-aware linting works |
| Vite's template now uses Oxlint, not ESLint | ESLint, as the brief asks |
| MapLibre 6 loads its worker from a file next to its own module, which Vite moves | `maplibreSetup.ts` gives the worker a URL that Vite serves. Checked: the dev server returns 200 for it, and the build emits it |
| OpenFreeMap credits come from the tile source | No extra code for them |
| The first build was one 1.3 MB JavaScript file | MapLibre now has its own file (1,077 kB, 297 kB gzipped). Our code is 221 kB, and the browser keeps MapLibre cached when only our code changes |

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| A class for the map, a hook for React | The map is imperative; React stays declarative | One more file than putting it all in a component |
| `useSyncExternalStore`, not `useState` plus `useEffect` | React's documented way to read outside state; no extra renders | A less familiar hook |
| The map is created in `mount`, not in the constructor | React may create a component's initial state twice in development, so creation must be cheap | None |
| An error before load means "failed"; a later load means "ready" again | A missing style shows nothing, but one failed tile still leaves a usable map | None |
| CSS Modules | Built into Vite; styles stay local to one component; easy for the owner to replace | None |
| Exact package versions | The same install everywhere, like the back end's pinned requirements | Updates are manual |
| No TanStack Query, router or `shared/` yet | Nothing uses them yet; they arrive with the first API call and the second page | The tree looks smaller than the final one |
| Build warning limit set to 1,100 kB | MapLibre alone is about 1,080 kB and cannot be split | A larger chunk of our own code would warn only above 1,100 kB |

### How to run and verify

From `frontend/` (Node 22.13 or later):

```bash
npm install
npm run dev          # open http://localhost:5173: a map of the US appears
npm run lint
npm run format:check
npm run typecheck
npm test             # expect 8 passed
npm run build
```

In the browser: zoom and pan should be smooth. The credits in the bottom-right corner list OpenFreeMap, OpenMapTiles, OpenStreetMap and Open-Meteo.

### Not verified yet

- The map was not opened in a real browser by me. I have no browser here. Please run `npm run dev` and check it.
- The CI `frontend` job has not run on GitHub yet.
- Phone-sized screens: the layout is a full-height flex column, but it has not been tried on a phone.
- HERE's display terms may need a HERE credit once routes are drawn. This will be checked in the map phase.

---

## Phase 3: Trip planning (sampler, planner, plan API)

Phase 3 is built in three steps: 3a sampler, 3b trip planner service, 3c plan API.

Scope comes from the assessment PDF, which is the source of truth. The PDF does not ask for login, saved trips or a health endpoint, so Phase 3 has none of them. The heatmap comes in Phase 5.

## Step 3a: Sampler (checkpoints, positions and ETAs)

### What was built

All in the domain: pure Python, no network.

| File | Job |
| --- | --- |
| `domain/sampling.py` | `checkpoint_miles()` and `sample_route()`: checkpoints at mile 0, every interval, and the destination, each with a position and an ETA |
| `domain/geo.py` | `distance_miles()` (haversine), `interpolate()`, `point_beside_midpoint()` (for detours in 3b), `share_near()` (route overlap, 3b), `simplify()` (smaller lines for the map, 3c) |
| `domain/local_time.py` | `local_to_utc()`: the driver's local departure time to UTC, with daylight saving time rules |
| `domain/entities.py` | New `Checkpoint` value: mile, point, ETA in UTC |

27 new tests: `test_sampling.py`, `test_geo.py`, `test_local_time.py`. A route builder for tests lives in `tests/builders.py`.

### How a checkpoint gets its position and ETA

HERE splits a route into **segments** (spans). Each segment has its own length and travel time, and speed is nearly constant inside one (Step 2a split spans at speed-limit changes for this reason).

For a checkpoint at mile 40:

1. Find the segment that contains mile 40.
2. Work out how far into that segment it is. Say 40% of the way.
3. **ETA** = departure + travel time of all earlier segments + 40% of this segment's time.
4. **Position** = the point 40% of the way along this segment's part of the drawn line.

```
sample_route(route, interval)
  -> checkpoint_miles(length, interval)        0, 25, 50, ..., destination
  -> _RouteTimeline(route)                     cumulative miles and seconds, built once
       .checkpoint_at(mile) for each mile      segment -> fraction -> ETA and point
  <- tuple[Checkpoint]
```

`_RouteTimeline` is a small class because it holds state: running totals computed once per route, then reused for every checkpoint.

### Checked against the real recorded route

Chicago to Denver (1,004.7 miles) from the HERE fixture, every 10 miles:

- 102 checkpoints, computed in 4 ms.
- Mile 500 is at 40.95, -96.42, near Lincoln, Nebraska, on I-80.
- The last checkpoint's ETA equals HERE's arrival time to the second.
- The drawn line measures 1,003.7 miles against HERE's 1,004.7 (0.1% apart), so the line and HERE's miles agree.

### Daylight saving time

The driver enters local time at the origin. `local_to_utc()` converts it:

| Case | Example (Chicago) | Result |
| --- | --- | --- |
| Normal | 13 Dec 2026 06:00 | 12:00 UTC |
| Clocks go back: the time happens twice | 1 Nov 2026 01:30 | The first one (daylight time): 06:30 UTC |
| Clocks go forward: the time never happens | 8 Mar 2026 02:30 | Refused with a clear message |

Arizona has no daylight saving time, so 8 Mar 02:30 is valid there; a test covers it.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| The sampler is in `domain/`, not `services/` | It is pure math with no I/O, so it is tested without fakes | Differs from the first plan, which listed it under services |
| ETA from HERE's segment times, not from distance over average speed | Each segment has its own speed: city streets and interstates differ | Inside one segment speed is assumed constant |
| Positions follow the segment's share of its own line | HERE's miles and the line's measured miles differ slightly; this keeps each checkpoint inside its segment | None found |
| Checkpoint miles are `count * interval`, not a running sum | Adding 0.1 again and again drifts; multiplying does not | None |
| Haversine distance | Accurate to about 0.5% for road trips, with no library | Not as exact as ellipsoid formulas; not needed here |
| Skipped local times are refused; repeated ones use the first | A driver cannot leave at a time that does not exist; picking silently would hide it | The driver must re-enter that one hour, once a year |

### How to run and verify

From `backend/`: `ruff check .`, `mypy`, `pytest` (expect 189 passed).

### Not verified yet

- `simplify()` and `share_near()` are tested here but first used in 3b and 3c.

## Step 3b: Trip planner service (routes, weather, risk, recommendation)

### What was built

| File | Job |
| --- | --- |
| `services/trip_planner.py` | `TripPlanner.plan(TripRequest) -> TripPlan`: the whole trip, from the driver's input to a recommendation |
| `services/route_options.py` | `RouteOptionsFinder`: HERE's main route and alternatives, plus detours until there are 3 |
| `core/errors.py` | New `InvalidInputError` (400, names the field) and `RouteNotFoundError` (422) |
| `tests/fakes.py` | In-memory routing, geocoding and weather providers that record what they were asked |

19 new tests: `test_route_options.py` (7) and `test_trip_planner.py` (12).

### Request flow

```
TripPlanner.plan(request)
  1. origin and destination at least 0.5 miles apart        else 400, field "destination"
  2. GeocodingProvider.time_zone_at(origin)                  HERE reverse geocode
  3. local_to_utc(departure_local, time zone)                daylight saving rules (3a)
     departure between now - 15 min and now + 7 days         else 400 with the allowed range
  4. RouteOptionsFinder.find(..., load + 35,000 lb)          1 to 3 HERE calls
  5. sample_route(route, interval) for each route            checkpoints with ETAs (3a)
  6. WeatherProvider.hourly_forecasts(all points, once)      Open-Meteo, 50 points per call
  7. for each checkpoint: forecast.reading_at(ETA)           hour rule (2b)
                          RiskEvaluator.evaluate(reading, load)
  8. summarize_route() for each route                        miles per level, average risk
  9. RouteRanker.recommend(summaries)                        the brief's order (Phase 1)
  <- TripPlan: time zone, departure, routes with checkpoints, recommendation, notes
```

The planner only connects pieces. Every rule lives in the domain, which Phase 1 and 3a test on its own.

### How the third route is found (detours)

HERE was asked for 2 alternatives but gave only 1 for Chicago to Denver (Step 2a). The PDF asks for 3 route options, so:

1. Draw a straight line from origin to destination.
2. Take its midpoint and move 20% of the line's length to the **left**. For Chicago to Denver that is about 180 miles.
3. Ask HERE for a truck route that must pass that point (`via`, without stopping).
4. Keep it only if both checks pass:
   - **Not much slower**: at most 30% longer than the fastest route.
   - **Not a copy**: put a point every 5 miles along the detour. If more than 80% of them are within 3 miles of a route we already have, it is the same road.
5. If there are still fewer than 3 routes, do the same on the **right**.
6. If there are still fewer than 3, show what exists and add a note that says why. A route is never invented.

A failed detour call (timeout, refusal) is logged and skipped, because the main routes already exist.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Gross weight for HERE = load + 35,000 lb empty truck | HERE's truck rules (bridges, roads) need the whole truck's weight; the brief's risk rules use the load alone | 35,000 lb is an assumption; it is a setting |
| One weather request for all routes | All routes share the start and end points, so those are asked once; fewer calls | A very long trip at 10 miles is many points (see Not verified) |
| Departure from 15 minutes ago to 7 days ahead | Open-Meteo forecasts 16 days; 7 leaves room for the trip and the 48-hour heatmap. The 15 minutes cover the time it takes to fill the form | A trip more than 7 days ahead is refused |
| Time zone from the origin's coordinates (HERE reverse geocode) | The back end does not trust the browser's clock or zone | One extra HERE call per plan |
| Detours to the left and right of the straight line | Simple to explain, no map data needed | It can miss a good third road, or find none near a coast |
| Overlap by points every 5 miles, compared pairwise | Easy to explain and test; a few milliseconds per check | Two roads within 3 miles of each other count as one |
| Route ids `route-a`, `route-b`, `route-c`; labels "Route A" and so on | Stable names for the map, the summaries and the reason text | Names say nothing about the roads |
| Services get providers and a clock through the constructor | Tests pass fakes and a fixed "now"; no patching | A small wiring function is needed (Step 3c) |

### How to run and verify

From `backend/`: `ruff check .`, `mypy` (now also checks `services/`), `pytest` (expect 208 passed).

### Not verified yet

- Detours against real HERE data. Checked with one real trip in Step 3c.
- Open-Meteo's per-minute limit with very long trips: coast to coast at 10 miles is about 900 points, 18 requests. If Open-Meteo counts each point as a call, that passes 600 per minute and the plan fails with a "busy" error.

## Step 3c: Plan API and address search API

### What was built

| File | Job |
| --- | --- |
| `api/serializers.py` | Checks the request (`PlanTripSerializer`) and shapes the response (`TripPlanSerializer`, `RouteSerializer`, `CheckpointSerializer`) |
| `api/views.py` | `PlanTripView` and `GeocodeView`: validate, call one service, serialize |
| `api/urls.py` | `POST /api/trips/plan` and `GET /api/geocode?q=` |
| `api/dependencies.py` | Builds the planner with the real HERE and Open-Meteo adapters. The only file that names them |
| `core/exception_handler.py` | Every error leaves as `{"error": {"code", "message", "field"}}` |
| `config/settings/base.py` | DRF settings (JSON only, no login yet, UTC times to the second) and `EMPTY_TRUCK_WEIGHT_LB = 35_000` |
| `requirements/base.txt` | Added `djangorestframework==3.18.3` and `tzdata==2026.6` (time zones on hosts without them) |

17 new tests in `tests/integration/test_trips_api.py`.

### Request flow

```
POST /api/trips/plan  (JSON)
  -> PlanTripView.post
       PlanTripSerializer: types, ranges, choices          else 400 + field
       build_trip_planner()                                 real providers (api/dependencies.py)
       TripPlanner.plan(TripRequest)                        Step 3b
       TripPlanSerializer(plan)                             rounding, [lng, lat], simplified line
  <- 200 JSON
any error -> api_exception_handler -> {"error": {...}} with the right HTTP status
```

### Request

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

### Response (shortened)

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
  "notes": []
}
```

- `weather` is `null` when the forecast has no data for that hour. The checkpoint is then `unknown`.
- `recommended_route_id` is `null` when every route has a No Travel checkpoint. The reason then suggests a later departure.
- `notes` says why there are fewer than 3 routes, if so.
- Times are UTC. The front end shows them in `time_zone`.

### Errors

One shape for every error:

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

### Address search

`GET /api/geocode?q=Denv` gives up to 5 US places:

```json
{"places": [{"label": "Denver, CO, United States", "lat": 39.74001, "lng": -104.99202}]}
```

`q` must be 2 to 100 characters.

### The real trip (Chicago to Denver, 34,000 lb, every 25 miles, leaving 13 Dec 06:00)

One real plan through the running server. It took 3.1 seconds and returned 107 KB.

| Route | Miles | Time | Checkpoints | Line points sent | Where it goes at the middle |
| --- | --- | --- | --- | --- | --- |
| A (HERE main) | 1,004.7 | 14 h 39 min | 42 | 1,005 | 40.82, -96.82: I-80 near Lincoln, NE |
| B (HERE alternative) | 1,116.9 | 16 h 55 min | 46 | 1,260 | 39.00, -95.70: I-70 near Lawrence, KS |
| C (detour) | 1,226.1 | 18 h 13 min | 51 | 1,245 | 38.19, -95.74: south of B, through Kansas |

- HERE again gave 2 routes. The detour gave a third: 24% slower than A, under the 30% limit, and a different road from B.
- Every checkpoint was Low (wind 4 to 15 mph, no rain or snow), so risk tied and the fastest route won. The reason says exactly that.
- Each last checkpoint is at the destination with ETA equal to HERE's arrival time.
- One extra Open-Meteo call checked that hours 8 to 9 days ahead are served without `forecast_days`. They are, so a 7-day departure limit plus a long trip is safe.

### Test it yourself in Postman

1. In `backend/`: `pip install -r requirements/dev.txt` (DRF is new), then `python manage.py runserver`. It warns about unapplied migrations; these endpoints do not use the database, so ignore it.
2. `POST http://127.0.0.1:8000/api/trips/plan`, Body, raw, JSON: the request above. Use a departure within the next 7 days.
3. `GET http://127.0.0.1:8000/api/geocode?q=Denv`.
4. Try errors: `"load_weight_lb": 0`, `"sample_interval_miles": 30`, a departure next month, or the same origin and destination.

The HERE key stays in `backend/.env`. It never appears in a request you send or a response you get.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| No saved trips, no login, no `trip_id` | The PDF does not ask for them; less to build and explain | A plan cannot be reopened by link |
| Concrete providers are built only in `api/dependencies.py` | Services know only interfaces, so they stay testable and swappable | One more small file |
| One `HttpClient` per process | Connections to HERE and Open-Meteo are reused | None |
| Lines simplified to 0.01 mile (about 16 m) before sending | 107 KB for three 1,000-mile routes instead of about 600 KB; the map draws faster | Up to 16 m off the real line at street zoom |
| Coordinates `[lng, lat]` | The order GeoJSON and MapLibre use, so the front end converts nothing | Differs from the request's `lat`, `lng` objects |
| Departure as a local time string, not a DRF date field | DRF would attach the server's zone (UTC); the time must stay in the origin's zone | A small custom field |
| JSON renderer only | The browsable API needs templates and sessions this service does not have | Use Postman instead of the browser |
| Every error, even an unknown bug, leaves as JSON | The front end reads errors one way | Tracebacks go to the log, not the page |

### How to run and verify

From `backend/`:

```
pip install -r requirements/dev.txt
ruff check .
ruff format --check .
mypy
python manage.py check
pytest            # expect 225 passed
```

### Not verified yet

- CORS: the browser app will call the API from another origin. Added with the front end in Phase 4.
- A very long trip at 10 miles (see Step 3b).
- HERE `notices` (route warnings) were empty on the real trip, so `warnings` was not seen with data.
- Render: not deployed yet.

---

## Phase 3 summary

| Step | Result |
| --- | --- |
| 3a | Sampler: checkpoints with positions and ETAs from HERE's segments; daylight saving handled |
| 3b | Trip planner: time zone, departure window, 3 routes with detours, one weather call set, risk, ranking |
| 3c | `POST /api/trips/plan`, `GET /api/geocode`, one error shape; a real Chicago to Denver trip returned 3 routes |

Tests: 162 before Phase 3, 225 after.

Not in Phase 3: the heatmap (Phase 5), login and saved trips (not asked for in the PDF), the health endpoint (skipped).
