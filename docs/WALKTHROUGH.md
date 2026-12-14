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
- Whether each point in a multi-point request counts as a separate call for the rate limit. Open-Meteo does not document it. **Answered in Step 5a:** Open-Meteo's maintainer says each location counts as at least one call.
- Render's free tier shares IP addresses, and Open-Meteo limits per IP. Another app on the same IP could use up the limit.
- A window past Open-Meteo's 16-day range should return HTTP 400. That was not tried live. The trip planner will limit departure times.
- No cache yet, and no API endpoint calls the adapter yet. Both come with the trip planner. (The planner came in Step 3b; the cache came later, in Step 5e.)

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
- Phase 5 added `heatmap` to this answer. See Step 5b.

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
{"places": [{"label": "Denver, CO, United States", "lat": 39.74001, "lng": -104.99202, "time_zone": "America/Denver"}]}
```

`q` must be 2 to 100 characters. `time_zone` was added in Step 4b; it is `null` when HERE gives none.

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

---

## Phase 4: Trip form, map and route summaries

The brief asks: "Show all routes, checkpoints, risk levels, ETAs, and route summaries on a map." Scope comes from `docs/ASSESSMENT.md`.

Phase 4 is built in four steps:

| Step | What |
| --- | --- |
| 4a | Plumbing: CORS, the API client, the server-data cache, answer checks |
| 4b | Trip form: address search, departure, load weight, sample interval |
| 4c | Map: route lines, checkpoint dots by risk, popups with ETA and weather |
| 4d | Route summaries, the recommendation, and selecting a route |

Packages for the whole phase: `django-cors-headers`, `@tanstack/react-query` and `zod`, plus `@types/geojson` in Step 4c (types only, already installed by MapLibre). Testing Library and jsdom were left out: components stay thin, and their logic lives in plain functions and classes that Node tests can run.

## Step 4a: Plumbing (CORS, API client, server-data cache)

Nothing changes on screen yet. The trip form (4b) is the first code that calls the API.

### What was built

Back end:

| File | Job |
| --- | --- |
| `requirements/base.txt` | `django-cors-headers==4.9.0` |
| `config/settings/base.py` | The `corsheaders` app and middleware (first in the list). CORS only under `/api/`, only `GET`, `POST`, `OPTIONS`, only `accept` and `content-type` headers |
| `config/settings/dev.py` | Allowed origin: the Vite dev server, `http://localhost:5173`, unless `.env` names others |
| `config/settings/prod.py` | `CORS_ALLOWED_ORIGINS` is required. The server refuses to start without it |
| `core/tests/test_cors.py` | 5 tests |

Front end:

| File | Job |
| --- | --- |
| `src/vite-env.d.ts` | Types for `import.meta.env`. A misspelled `VITE_` name is a type error |
| `shared/api/config.ts` | `API_BASE_URL` and the default time limit (15 seconds) |
| `shared/api/ApiError.ts` | One error class for every failure: `status`, `code`, `message`, `field` |
| `shared/api/ApiClient.ts` | `ApiClient` class: `get` and `post`, time limit, error JSON to `ApiError`, Zod check of the answer |
| `shared/api/index.ts` | What other code may import from `shared/api`, and the one `apiClient` |
| `app/providers/queryClient.ts` | The TanStack Query cache and its retry rule |
| `app/providers/AppProviders.tsx` | Puts the cache around the whole app |
| `features/trip-planner/lib/schemas.ts` | Zod schemas for the plan answer and the address search answer |
| `features/trip-planner/types.ts` | TypeScript types made from the schemas, plus `TripRequest` |
| `features/trip-planner/config.ts` | Sample intervals 10, 25, 50; the plan's time limit (60 seconds) |
| `features/trip-planner/lib/tripApi.ts` | `planTrip()` and `searchPlaces()` |
| `features/trip-planner/lib/fixtures/tripPlan.json` | A real answer from the back end's serializer, made with fake providers |

Tests: 5 new on the back end (230 in all), 25 new on the front end (33 in all).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `backend/config/settings/base.py` (the CORS block), then `dev.py` and `prod.py` | Who may call the API from a browser |
| 2 | `backend/core/tests/test_cors.py` | The same rules as examples |
| 3 | `frontend/src/shared/api/ApiError.ts` | The one error shape the UI will see |
| 4 | `frontend/src/shared/api/ApiClient.ts` | Read `request()` first, then the helpers below it in order: `startDeadline`, `readJson`, `errorFromAnswer`, `parseAnswer`, `explainFailure` |
| 5 | `frontend/src/shared/api/ApiClient.test.ts` | One test per way a call can fail |
| 6 | `frontend/src/features/trip-planner/lib/schemas.ts` next to `backend/apps/trips/api/serializers.py` | The same answer, described on both sides |
| 7 | `features/trip-planner/types.ts`, `config.ts`, `lib/tripApi.ts` | Types from the schemas, and the two calls 4b will use |
| 8 | `app/providers/queryClient.ts`, `AppProviders.tsx`, `app/App.tsx` | How the cache is set up and placed around the app |

### What CORS is

- An **origin** is scheme, host and port. `http://localhost:5173` (the front end) and `http://localhost:8000` (the back end) are two origins.
- The browser sends a call to another origin, but hides the answer from JavaScript unless the answer says `Access-Control-Allow-Origin: http://localhost:5173`.
- Before a JSON `POST`, the browser first asks permission with an `OPTIONS` request, the **preflight**.
- `django-cors-headers` answers the preflight and adds the header to every answer for an allowed origin.
- Only browsers enforce CORS. Postman and curl ignore it. CORS protects people's browsers from other websites reading answers; it does not lock the API.

### Request flow

```
component (from 4b) -> TanStack Query: useQuery (address search) / useMutation (plan)
  -> searchPlaces(q) / planTrip(request)             features/trip-planner/lib/tripApi.ts
     -> apiClient.get / post                          shared/api/ApiClient.ts
          startDeadline(15 s, or 60 s for a plan, plus TanStack's cancel signal)
          fetch(API_BASE_URL + path)  --CORS-->  Django: CorsMiddleware -> view
          readJson(answer)
          not 2xx  -> errorFromAnswer  -> ApiError(status, code, message, field)
          2xx      -> Zod safeParse    -> data, or ApiError "bad_response"
          no answer / time is up       -> ApiError "network_error" / "timeout"
  <- typed data (TripPlan, Place[]) or ApiError
```

### Error codes made in the browser

The back end's codes (Step 3c) pass through unchanged. The browser adds four:

| `code` | When | Retried by the browser |
| --- | --- | --- |
| `network_error` | No answer at all: server down, connection lost | Once |
| `timeout` | No answer within the time limit | No |
| `http_error` | An error status without our error JSON, such as a proxy's HTML page | No |
| `bad_response` | The answer does not match the schema | No |

### What the real checks taught us

The dev server was started and called with curl, the way a browser would call it. No call reached HERE.

| Finding | Decision |
| --- | --- |
| The library's defaults allow `PUT`, `PATCH`, `DELETE` and the `authorization` and `x-csrftoken` headers | Limited to what the API uses: `GET`, `POST`, `OPTIONS`, `accept`, `content-type` |
| A preflight gets `200` and `Access-Control-Max-Age: 86400` | The browser asks once a day per URL, not before every plan |
| A 400 answer carries the CORS header too | The form can show the back end's message, such as "Ensure this field has at least 2 characters." |
| The library's own system check refuses an origin with a trailing slash (`corsheaders.E014`) | `manage.py check` catches the most common deploy typo |
| Full Zod made our code 329 kB (100 kB gzipped); `zod/mini` made it 263 kB (82 kB gzipped) | `zod/mini`: the same checks, 18 kB less to download. The brief grades performance |
| TanStack's retry function gets `failureCount` 0 after the first failure (read in its source, `retryer.ts`) | `failureCount < 1` means exactly one retry |

Bundle: our code was 221 kB before 4a and is 263 kB (82 kB gzipped) now. MapLibre's own file did not change.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| CORS on the back end, not a Vite dev proxy | The hosted front end and API will be on different origins, so CORS is needed anyway; development then works like production | One package |
| CORS middleware first in the list | It must add headers even to answers that later middleware returns early | None |
| Production refuses to start without `CORS_ALLOWED_ORIGINS` | Without it every browser call fails, which is harder to notice | Must be set on the host |
| `ApiClient` is a class that receives `fetch` | The same idea as the back end's providers: tests pass a fake, nothing global is patched | A little more code than one function |
| Every failure becomes an `ApiError`, except the caller's own cancel | The UI handles errors one way. TanStack Query must get its own cancel back to ignore it | None |
| Time limit built from `AbortController` and `setTimeout`, not `AbortSignal.any` | `AbortSignal.any` exists only in browsers from 2024; older Safari lacks it | About 15 lines |
| The time limit also covers reading the body | A body can stall after the headers arrive | None |
| Every answer is checked with Zod | TypeScript types do not exist at runtime. If the back end changes a field, the app shows a clear error and logs the field, instead of a broken screen | About 10 kB, and microseconds per answer |
| Types are made from the schemas (`z.infer`) | One description; the type and the check cannot disagree | Types are read through Zod's helper |
| `zod/mini`, not full Zod | 18 kB less gzipped; the brief grades performance | `z.nullable(x)` instead of `x.nullable()`; developer messages say "Invalid input" with the field path, because mini ships no English texts |
| API field names stay snake_case (`load_weight_lb`) | The same name on both sides, so one search finds both | Not the usual camelCase of TypeScript |
| The browser retries only a network failure, once | The back end already retries providers; retrying error answers would multiply HERE and Open-Meteo calls | A real outage shows its message sooner |
| `refetchOnWindowFocus: false` | Every refetch costs provider calls, and nothing must refresh on tab focus | Data refreshes only when asked |
| Plan time limit 60 s, others 15 s | A plan makes several provider calls with back-end retries; a search is one call | A stuck plan waits a minute before its message |
| Production build without `VITE_API_BASE_URL` stops on load with a clear console error | A wrong guess would fail later and less clearly | Must be set when building on the host |
| The test fixture comes from the real serializer | The schema test checks the shape the back end really sends | Re-make it when the serializer changes (below) |
| No Testing Library, jsdom or TanStack ESLint plugin | Fewer packages; logic lives in plain TypeScript | Components are checked by hand in the browser |

### How the fixture was made

From `backend/` with the virtual environment active, run `python manage.py shell` and paste:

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

### Test it yourself in Postman

1. In `backend/`: `pip install -r requirements/dev.txt` (the new package), then `python manage.py runserver`.
2. `OPTIONS http://127.0.0.1:8000/api/trips/plan` with headers `Origin: http://localhost:5173`, `Access-Control-Request-Method: POST`, `Access-Control-Request-Headers: content-type`. Expect `200` and, in the Headers tab, `Access-Control-Allow-Origin: http://localhost:5173`.
3. `GET http://127.0.0.1:8000/api/geocode?q=x` with `Origin: http://localhost:5173`. Expect `400`, the error JSON, and the same header.
4. Repeat step 3 with `Origin: https://other.example`. Expect no `Access-Control-Allow-Origin` header.

### How to run and verify

From `backend/`:

```
pip install -r requirements/dev.txt
ruff check .
ruff format --check .
mypy
python manage.py check
pytest            # expect 230 passed
```

From `frontend/`:

```
npm install       # adds @tanstack/react-query and zod
npm run lint
npm run format:check
npm run typecheck
npm test          # expect 33 passed
npm run build     # our chunk: about 263 kB, 82 kB gzipped
```

### Not verified yet

- A real browser calling the API: nothing on screen calls it until 4b.
- The hosted front end's origin is not known yet. `CORS_ALLOWED_ORIGINS` is set on the host in Phase 7.
- A free host that sleeps when idle can be slow on the first call. The 15-second limit for address search may be too short then. Checked in Phase 7.

## Step 4b: Trip form

> **DESIGN: placeholder only. The owner designs the final UI.** The form has layout styles only.

### What was built

Back end:

| File | Job |
| --- | --- |
| `api/serializers.py` | `PlaceSerializer` now also sends `time_zone`. HERE already gave it and the adapter already read it (Step 2a); it was just not sent |
| `tests/integration/test_trips_api.py` | The address search test expects `time_zone`; 1 new test for `null` |

Front end (in `features/trip-planner/` unless the path says otherwise):

| File | Job |
| --- | --- |
| `components/TripForm.tsx` | The form: origin, destination, departure, load weight, sample interval, "Plan trip" |
| `components/PlaceField.tsx` | One address field with suggestions (a combobox) |
| `components/PlanStatus.tsx` | One live line: "Planning…", or the route count, the reason and the notes |
| `components/TripForm.module.css` | Placeholder layout |
| `hooks/useTripForm.ts` | The form's values and errors; the departure follows the origin's time zone |
| `hooks/useTripPlan.ts` | The plan call (TanStack `useMutation`) |
| `hooks/usePlaceSearch.ts` | Address search: waits for typing to pause, caches answers, cancels old searches (TanStack `useQuery`) |
| `hooks/useCombobox.ts` | Keys and the suggestion list of an address field |
| `hooks/useDebouncedValue.ts` | A value that updates only after it stops changing for 300 ms |
| `lib/tripForm.ts` | The form's shape, the same checks as the back end, and where a server error is shown |
| `lib/localTime.ts` | Local times in the origin's zone: the default departure and the allowed window |
| `lib/comboboxState.ts` | The suggestion list's state as a pure reducer |
| `config.ts` | Limits mirrored from the back end; search timing |
| `index.ts` | Public API: `TripForm`, `PlanStatus`, `useTripPlan`, types |
| `app/TripPlannerScreen.tsx` | The screen: holds the plan; form and status in the side panel, map in the main area |
| `app/AppLayout.tsx`, `AppLayout.module.css` | A side panel next to the map; on narrow screens it sits above the map |
| `app/App.tsx` | Providers around the screen |

Tests: 44 new on the front end (77 in all), 1 new on the back end (231 in all).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `lib/tripForm.ts`, then `tripForm.test.ts` | What the form holds and every rule, without React |
| 2 | `lib/localTime.ts`, then `localTime.test.ts` | Why the departure is in the origin's time zone |
| 3 | `hooks/useTripForm.ts` | State and handlers built on 1 and 2 |
| 4 | `hooks/useTripPlan.ts` | The plan call |
| 5 | `components/TripForm.tsx` | How the values reach the inputs, and `errorFor` |
| 6 | `lib/comboboxState.ts` and its test, then `hooks/useCombobox.ts` | The keyboard rules of an address field |
| 7 | `hooks/useDebouncedValue.ts`, `hooks/usePlaceSearch.ts` | The address search |
| 8 | `components/PlaceField.tsx` | 6 and 7 together, with the ARIA attributes |
| 9 | `components/PlanStatus.tsx`, `index.ts` | The status line and the public API |
| 10 | `app/TripPlannerScreen.tsx`, `app/AppLayout.tsx`, `app/App.tsx` | How the screen is put together |
| 11 | `backend/apps/trips/api/serializers.py` (`PlaceSerializer`) | The one back-end change |

### How the form works

```
Typing "Chic" in Origin
  PlaceField -> useCombobox.handleTextChange      the list opens, nothing highlighted
             -> useTripForm.setPlaceText          text = "Chic", place = none
  usePlaceSearch: 300 ms after the last key
     -> useQuery(['places', 'Chic']) -> GET /api/geocode?q=Chic
        newer text cancels the older search; text seen before comes from the cache
  Down / Up highlight a suggestion, Enter or a click chooses it
  useTripForm.choosePlace('origin', Chicago)
     -> text = label, place = Chicago (time zone America/Chicago)
     -> departure = next full hour in Chicago, unless the driver already picked a time
     -> picker limits = 15 minutes ago to 7 days ahead, in Chicago

"Plan trip"
  useTripForm.submit -> validateTripForm(values, now)
     problems -> one message under each field, no call
     fine     -> TripRequest -> useTripPlan.submit -> POST /api/trips/plan (60 s limit)
  PlanStatus: "Planning routes and checking the weather…" -> "3 routes planned. <reason>"
  error from the back end -> formErrorOf -> under the field it names, or one message for the form
```

### Why the departure follows the origin's time zone

The back end reads `departure_local` as the clock time at the origin. The browser only knows its own zone.

Example: a driver in Los Angeles at 10:20 plans a trip from Chicago, where it is 12:20. A form that filled in "the next hour" by the browser's clock would send 11:00. That is already past in Chicago, so the back end would refuse it.

HERE's address search already returns each place's time zone (Step 2a). `/api/geocode` now sends it, so the form fills in the next full hour at the origin and shows the zone under the field.

### Address field: keyboard and screen readers

It follows the WAI-ARIA combobox pattern ("list autocomplete"). Focus stays in the text box; the highlighted suggestion is announced through `aria-activedescendant`.

| Key or action | What happens |
| --- | --- |
| Typing | Suggestions appear 300 ms after the last key |
| Down / Up | Highlight the next or previous suggestion; wraps at both ends |
| Enter | With a highlight: choose it. Without: submit the form |
| Escape | Close the list |
| Click on a suggestion | Choose it |
| Leaving the field | The list closes. Text without a choice gives "Choose a place from the list" on submit |

### What the real checks taught us

| Finding | Decision |
| --- | --- |
| HERE's real search for "Denv" gave a time zone for every place (`America/Denver`), and the answer carried the CORS header | The default departure can use it |
| `@types/react` 19.3 marks `FormEvent` as deprecated | `SubmitEvent` |
| `react-dom/server`, already part of React, renders a component to HTML in Node | Component tests with no new package |
| Our code grew from 263 kB to 295 kB (82 kB to 92 kB gzipped) | TanStack's hooks and the form. MapLibre's file did not change |

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| `time_zone` added to `/api/geocode` | The default departure and the checks use the origin's zone, with no extra call | A change to the API; a client that does not know the field ignores it |
| The departure follows the origin until the driver picks a time | A correct default that never overwrites the driver's choice | One more piece of state |
| The form checks the same limits as the back end | Most mistakes show at once, without a 3-second call | The limits live in two places (`config.ts` names the back-end files); the back end stays the judge |
| The departure window is checked only when the origin's zone is known | A comparison in the wrong zone would be wrong | Without a zone, only the back end checks |
| Local times are compared as text | In one zone and one format, text order is time order | Near a daylight saving change it can be off by an hour; the back end decides |
| A place must be chosen from the list | A route needs exact coordinates, and typed text could match many places | One more click or key |
| Own combobox, not `<datalist>` | A datalist gives back text only, not coordinates, and works differently in each browser | About 100 lines, with a tested reducer |
| The suggestion list sits in the page flow, not floating | No colors or layers are needed in the placeholder style | The fields below move down while it is open |
| Search waits 300 ms, caches answers for the visit, cancels replaced searches | Fewer HERE calls, and a late answer can never replace a newer one | A short wait before suggestions |
| The plan is a mutation, not a query | The driver starts it; it must never run again by itself | Plans are not cached |
| A server error shows under the field it names and clears when the driver edits | One place to look | A form-wide error also clears on any edit |
| The plan state lives in `TripPlannerScreen` | The map (4c) and the summaries (4d) need it too, and features stay separate | Props pass through the screen |
| Form keys are the API's field names | A back-end error finds its field with no lookup table | snake_case keys in TypeScript |
| Component tests render to HTML | No new package | Typing and clicking are not covered by tests; checked by hand |
| `noValidate` on the form | One style of message, tested | The browser's own error bubbles are off |

### Try it in the browser

1. Back end: `python manage.py runserver`.
2. Front end: `npm run dev`, then open `http://localhost:5173`.
3. Origin: type "Chic", press Down, then Enter. The departure changes to the next full hour in Chicago, and the hint shows `America/Chicago`.
4. Destination: type "Denv" and click Denver.
5. Load weight 34000, every 25 miles, "Plan trip". The button shows "Planning…", then the status line shows "3 routes planned." and the reason.
6. Errors: press "Plan trip" on an empty form; enter 70000 lb; choose the same city twice; type "Chic" without choosing.
7. Keyboard only: Tab through every field; Escape closes the list.

The map does not change yet: routes are drawn in Step 4c.

### How to run and verify

From `backend/`: `ruff check .`, `ruff format --check .`, `mypy`, `pytest` (expect 231 passed).

From `frontend/`: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test` (expect 77 passed), `npm run build`.

### Not verified yet

- Typing, clicking and the keyboard in a real browser: I have no browser here. Please follow "Try it in the browser".
- A screen reader (NVDA or VoiceOver).
- The layout on a phone.
- A real plan sent from the form. The plan API was checked with a real trip in Step 3c, and a test checks that the form sends the same body, but the two were not run together.
- After a failed submit, focus did not move to the first wrong field. Fixed in Step 4d.

## Step 4c: Map (routes, checkpoint dots, popups)

> **DESIGN: placeholder only. The owner designs the final UI.** A map cannot draw a line without a color, so the map's colors are placeholders kept in one file, `route-map/palette.ts`.

### What was built

In `frontend/src/features/` (the back end did not change):

| File | Job |
| --- | --- |
| `route-map/palette.ts` | PLACEHOLDER colors: one per risk level, the route lines, the ring around each dot |
| `route-map/config.ts` | HERE's copyright notice added to the map credits; zoom padding, click tolerance, line and dot sizes |
| `route-map/lib/planFeatures.ts` | The plan as GeoJSON: one line per route, one dot per checkpoint, and the box around the trip |
| `route-map/lib/planLayers.ts` | 2 sources and 4 layers (other routes, their dots, the selected route, its dots), and the filters for a selection |
| `route-map/lib/RoutePlanLayer.ts` | Class: adds the layers to a loaded map, draws a plan, selects a route, handles clicks, opens the popup |
| `route-map/lib/popupContent.ts` | The popup's DOM, built with `textContent` |
| `route-map/lib/MapController.ts` | Also keeps the plan and the selection, creates `RoutePlanLayer` when the map loads, and tells listeners which route was clicked |
| `route-map/hooks/useMapController.ts` | Now returns the controller as well as the status |
| `route-map/hooks/usePlanOnMap.ts` | Three effects: the plan, the selection, the click listener |
| `route-map/components/RouteMap.tsx` | Takes `plan`, `selectedRouteId` and `onSelectRoute` |
| `route-map/components/RiskLegend.tsx`, `.module.css` | What each dot color means, in words |
| `trip-planner/lib/format.ts` | Text for numbers and times: miles, durations, wind, rain, risk with its cause, times in the origin's zone. `describeCheckpoint` gives the popup's rows |
| `trip-planner/index.ts` | Also exports `describeCheckpoint`, `RISK_LABELS` and `RISK_LEVELS` for the map |
| `package.json` | `@types/geojson` 7946.0.16, types only (see below) |

Tests: 40 new on the front end (117 in all).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `route-map/palette.ts`, `route-map/config.ts` | The colors and sizes everything else uses |
| 2 | `route-map/lib/planFeatures.ts`, then its test | How a plan becomes GeoJSON |
| 3 | `route-map/lib/planLayers.ts`, then its test | The 4 layers, and why selecting needs only filters |
| 4 | `trip-planner/lib/format.ts`, then its test | How every value reads; the cards in 4d use it too |
| 5 | `route-map/lib/popupContent.ts` | The popup's markup |
| 6 | `route-map/lib/RoutePlanLayer.ts`, then its test | Read `constructor`, `setPlan`, `select`, then `handleClick` -> `hitAt` -> `openPopup` |
| 7 | `route-map/lib/MapController.ts`, then its test | Where the layer is created, and how a plan that arrives early is kept |
| 8 | `route-map/hooks/useMapController.ts`, `hooks/usePlanOnMap.ts` | How React hands data to the controller |
| 9 | `route-map/components/RouteMap.tsx`, `RiskLegend.tsx` | The component, which only renders |

### How the map draws a plan

```
useTripPlan gives a plan -> TripPlannerScreen -> <RouteMap plan selectedRouteId onSelectRoute>
  usePlanOnMap effect -> MapController.showPlan(plan)
     map still loading -> plan kept; drawn on 'load'
     map loaded        -> RoutePlanLayer.setPlan(plan)
        routeFeatures(plan)      -> source "plan-routes".setData       (one line per route)
        checkpointFeatures(plan) -> source "plan-checkpoints".setData  (one dot per checkpoint)
        planBounds(plan)         -> map.fitBounds(box, 48 px padding)
  usePlanOnMap effect -> MapController.selectRoute(id) -> RoutePlanLayer.select(id) -> setFilter x 4

Click on the map
  RoutePlanLayer.handleClick -> queryRenderedFeatures(box of 6 px around the click, 4 layers)
     a dot  -> popup: mile, ETA, risk and its cause, wind, gusts, rain, snow, missing data
               and report the dot's route
     a line -> report its route, close the popup
     none   -> close the popup
  report -> MapController listeners -> useRouteSelection.selectRoute (Step 4d)
         -> React re-renders the cards -> selectRoute -> filters
```

The map is never in React state, and React does not re-render to draw. A new plan sends its data to MapLibre once; a new selection changes four filters.

### The four layers

Bottom to top:

| Layer | Draws | Filter |
| --- | --- | --- |
| `plan-routes-other` | Other routes: thin, gray | `routeId != selected` |
| `plan-checkpoints-other` | Their dots: small | `routeId != selected` |
| `plan-route-selected` | The selected route: thick, blue | `routeId == selected` |
| `plan-checkpoints-selected` | Its dots: large | `routeId == selected` |

Inside a dot layer, `circle-sort-key` draws worse levels on top: Low 0, Unknown 1, Moderate 2, High 3, Severe 4, No Travel 5. A Severe dot is never hidden under a Low one.

### HERE's terms (read for this step)

The HERE Platform Terms (effective 14 November 2026) were read:

- Section 8.a: HERE's copyright notices must be present on HERE results. The map credits now say "Routes and places © 2026 HERE", next to OpenStreetMap and Open-Meteo.
- Section 2.a allows layering and combining non-HERE content with HERE results, if attribution tells them apart. Each source is named in the credits.
- Section 2.a, caching: results may be cached up to 30 days when HERE sends no caching header. The browser keeps a plan in memory for the visit only; the back end stores nothing.
- Section 3.c.iii forbids exposing HERE materials to an open database whose licence would force their disclosure. OpenStreetMap's data uses such a licence (ODbL). We draw HERE's route on top of OSM tiles and never add HERE data to OSM. My reading is that this is allowed, but it is a legal reading, not something a test can check. **The owner accepted this reading on 13 Dec 2026 (start of Phase 5).**
- Not read: the HERE Brand Guidelines (where on screen the notice goes) and the US service terms page, which answered HTTP 503 twice.

### What the real checks taught us

A real plan was requested from the dev server: Chicago to Denver, 34,000 lb, every 10 miles, 4 seconds. The answer was saved in the scratchpad, outside the repo, and run through the front-end code in a temporary test, deleted afterwards.

| Finding | Decision |
| --- | --- |
| 3 routes with 1,005, 1,260 and 1,245 line points, and 339 checkpoints | 2 sources and 4 layers is a small load for MapLibre. Making the GeoJSON took 3 ms in Node |
| The real answer passed the Zod schema | The schema matches the live back end |
| MapLibre's types name the `GeoJSON` namespace from `@types/geojson`, but our build did not load it. With `skipLibCheck`, MapLibre's `setData` then took anything | `@types/geojson` declared at the version MapLibre already installed: nothing new downloaded, and `setData` is type-checked now |
| MapLibre's popup closes itself on any map click by default | `closeOnClick: false`. The layer closes it, so a click on another dot moves the popup |
| MapLibre puts popups inside our container, and `map.remove()` removes only its canvas and controls (read in its source) | `RoutePlanLayer.destroy()` closes the popup, so Strict Mode leaves no stray popup |
| MapLibre's camera skips the animation when the system asks for reduced motion (read in its source) | No extra code for `fitBounds` |
| Every checkpoint of the real trip was Low (calm weather that night) | Higher levels are covered by tests with built plans |

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| A second class, `RoutePlanLayer`, next to `MapController` | `MapController` handles the map's life; `RoutePlanLayer` draws one plan. The heatmap (Phase 5) can be one more layer class | One more file |
| Selection through filters, not new data | A click sends nothing to MapLibre's worker; four cheap calls | Four layers instead of two |
| Features carry only ids and the level; a click looks the checkpoint up in the plan | MapLibre turns nested properties into strings, and small features tile faster | One lookup per click |
| A 6-pixel box around the click; dots before lines | A 3-pixel line is hard to hit, and dots sit on the lines | A click between two routes picks the top one |
| Popup text through `textContent` | Data can never become HTML | The popup's markup is not unit-tested (no DOM in tests) |
| Times in the origin's zone, with the zone's name | The departure was typed in that zone; one zone for the whole trip | Arrival in Denver shows as CST, not MST |
| Wind with one decimal | 24.6 mph (Low) never reads as 25 (Moderate) | |
| The legend sits over the map with the `Canvas` and `CanvasText` system colors | Text on map tiles cannot be read without a background. These are the browser's own page colors, not a design | A small exception to "no colors in CSS"; the owner restyles it |
| `route-map` imports types and text formats from `trip-planner` | The plan belongs to `trip-planner`; the dependency points one way only | The map feature needs the trip planner |
| Route lines are drawn above the base map's labels | Routes must stay visible | Place names under a route are covered |
| No zoom when the selection changes | After a plan, every route is already in view | Zooming to one route is done by hand |

### Try it in the browser

1. Back end: `python manage.py runserver`. Front end: `npm run dev`, then open `http://localhost:5173`.
2. Plan Chicago to Denver, 34,000 lb, every 25 miles.
3. The map zooms to the trip and shows 3 lines. The recommended route is thick and on top, with large dots. The legend is at the bottom left.
4. Click a dot: a popup with mile, ETA (CST), risk, wind, gusts, rain and snow. Click another dot: the popup moves. Click empty map: it closes.
5. Click a thin line: it becomes the thick one, and its card is selected (Step 4d).
6. Open the credits (bottom right): OpenFreeMap, OpenMapTiles, OpenStreetMap, Open-Meteo and HERE.
7. Plan again: the old routes disappear while the new plan is made, then the map zooms to it.

### How to run and verify

From `frontend/`: `npm install` (records `@types/geojson`), `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`, `npm run build`.

### Not verified yet

- Drawing, clicking and popups in a real browser: I have no browser here. Please follow "Try it in the browser".
- Touch on a phone.
- Color-blind users: the colors differ in hue and brightness, and the popups, legend and tables say each level in words. Not checked with a simulator.
- Where HERE's brand guidelines want the notice. (The ODbL question above was decided by the owner in Phase 5.)
- Frame rate in a real browser. 339 dots and 3 lines are small, but this was not measured.

## Step 4d: Route summaries and selection

> **DESIGN: placeholder only. The owner designs the final UI.**

### What was built

In `frontend/src/` (the back end did not change):

| File | Job |
| --- | --- |
| `features/trip-planner/lib/routeOrder.ts` | `rankRoutes`: ranked routes best first, then those left out for a No Travel checkpoint. `defaultRouteId`: the route to show first |
| `features/trip-planner/hooks/useRouteSelection.ts` | The selected route. Starts on the recommended route; a new plan starts over |
| `features/trip-planner/components/RouteSummaries.tsx` | "Routes": the reason, the notes, one card per route in ranked order |
| `features/trip-planner/components/RouteCard.tsx` | Standing (Recommended, Ranked 2 of 3, or Not ranked), a "Show on the map" radio, distance, driving time, arrival, average risk, miles per level, warnings |
| `features/trip-planner/components/CheckpointTable.tsx` | For the selected route only: every checkpoint in a table, inside a closed `<details>` |
| `features/trip-planner/components/RouteSummaries.module.css` | Placeholder layout |
| `features/trip-planner/components/PlanStatus.tsx` | Now short: "3 routes planned. Route A is recommended." The reason moved to the summaries |
| `app/TripPlannerScreen.tsx` | Holds the selection and gives it to the summaries and the map |
| `features/trip-planner/lib/tripForm.ts`, `hooks/useTripForm.ts`, `components/TripForm.tsx`, `components/PlaceField.tsx` | Left over from 4b: after a failed submit, focus moves to the first wrong field. Each control is named after its API field |
| `features/trip-planner/lib/fixtures/plans.ts` | Test plans: the recorded one, and a three-route plan built from it |

Tests: 15 new on the front end (132 in all).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `lib/routeOrder.ts`, then its test | The order of the cards, without React |
| 2 | `hooks/useRouteSelection.ts` | How one selection serves the cards and the map |
| 3 | `components/RouteSummaries.tsx`, `RouteCard.tsx`, `CheckpointTable.tsx`, then `RouteSummaries.test.tsx` | What the driver reads |
| 4 | `components/PlanStatus.tsx` | The short live line |
| 5 | `app/TripPlannerScreen.tsx` | Where the cards and the map meet |
| 6 | `lib/tripForm.ts` (`firstInvalidField`), then `hooks/useTripForm.ts` (`submit`, `focusField`) | The focus fix |

### How the selection stays in step

```
a plan arrives  -> useRouteSelection: no choice for this plan -> the recommended route
radio in a card -> selectRoute(id) -> choice = { plan, routeId }
click on the map -> MapController listener -> the same selectRoute(id)
selectedRouteId -> RouteSummaries: the checked radio, the outline, the checkpoint table
                -> RouteMap -> usePlanOnMap -> four layer filters
a new plan      -> the stored choice belongs to the old plan -> the new recommended route
```

The choice is stored together with its plan, so a new plan resets it without an effect.

### Card order

| The back end sends | The cards show |
| --- | --- |
| Routes A, C, B; ranked A, B; C has a No Travel checkpoint | A (Recommended), B (Ranked 2 of 2), C (Not ranked: it has a No Travel checkpoint) |
| Every route has No Travel, so no recommendation | All "Not ranked", in the back end's order; the first is selected; the status says "No route is recommended." |

The front end never ranks. It only follows `ranked_route_ids`, so there is one ranking, tested in the back end.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Radio buttons, not buttons | One route at a time; arrow keys move between them; screen readers say "1 of 3, checked" | Arrow keys change the map at once |
| The selection lives in `TripPlannerScreen` | The map and the cards share it, and the features stay apart | Props pass through the screen |
| The choice is stored with its plan; no effect resets it | React's advice: derive values, do not sync them with an effect. No extra render | A small object in state |
| The checkpoint table only for the selected route, in a closed `<details>` | A short page. The table is the keyboard and screen reader way to read what the dots show | One more click |
| Each card lists all six levels, zeros too | The same rows in every card are easy to compare | Longer cards |
| `PlanStatus` shortened | A live region is read aloud, so it should be short; the full reason is on screen | |
| Focus after `flushSync` | The message is in the page when focus arrives, so a screen reader reads the field with its message | One synchronous render |
| A card does not scroll into view after a map click | On a phone the panel is above the map, and scrolling would move the map off screen | On a desktop, a card below the panel's edge stays there |

### Try it in the browser

1. Plan Chicago to Denver. Below the status line: "Routes", the reason, and three cards, the recommended one first.
2. Tab to a card's radio and use the arrow keys: the map highlights each route in turn.
3. Click a route on the map: its card's radio becomes checked.
4. Open "Checkpoints (N)" and compare a row with that dot's popup on the map.
5. Press "Plan trip" on an empty form: focus moves to Origin.
6. Fill everything correctly but type 70000 lb: focus moves to Load weight.

### How to run and verify

From `frontend/`: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test` (expect 132 passed), `npm run build` (our code: 307 kB, 96 kB gzipped).

From `backend/` (unchanged since 4b): `pytest` (expect 231 passed).

### Not verified yet

- The cards, radios and focus in a real browser, with a screen reader, and on a phone.
- A live No Travel plan: the real trip had calm weather. Built test plans cover it.
- An error from the back end that names a field does not move focus. Only the form's own checks do.

## Phase 4 summary

| Step | Result |
| --- | --- |
| 4a | CORS, the API client, the TanStack Query cache, Zod checks of every answer |
| 4b | The trip form with address search; the departure follows the origin's time zone |
| 4c | The map: routes, checkpoint dots by risk, popups with ETA and weather, the HERE credit |
| 4d | Route summaries in ranked order, one selection shared by the cards and the map, focus on the first wrong field |

Tests: back end 225 before Phase 4, 231 after; front end 8 before, 132 after.

Bundle: our code went from 221 kB to 307 kB (96 kB gzipped). MapLibre's own file did not change (1,085 kB, 299 kB gzipped).

Packages added: `django-cors-headers`, `@tanstack/react-query`, `zod`, and `@types/geojson` (types only).

Not in Phase 4: the heatmap with its 0 to 48 hour slider (Phase 5) and the hosted app (Phase 7).

---

## Phase 5: Weather heatmap with a 0 to 48 hour slider

The brief asks: "Show a weather heatmap along the trip corridor with a 0–48 hour forecast slider." Scope comes from `docs/ASSESSMENT.md`.

Phase 5 is built in four steps, plus a weather cache the owner asked for during Step 5d:

| Step | What |
| --- | --- |
| 5a | Research, and the corridor grid (domain) |
| 5b | Weather for every cell and hour, inside the plan answer |
| 5c | The heatmap layer on the map |
| 5d | The slider, and the docs |
| 5e | A weather cache, to stay inside Open-Meteo's free limits |

### The owner's decisions (13 Dec 2026, before any code)

| # | Question | Decision | Why |
| --- | --- | --- | --- |
| 1 | What is hour 0 of the slider? | The departure time | Departure may be up to 7 days ahead. "Now to now + 48 h" could miss the whole trip |
| 2 | What does a cell show? | The risk level for this truck's load | The same `RiskEvaluator` and the same colors and legend as the checkpoints |
| 3 | Where does the data come from? | Inside the `POST /api/trips/plan` answer | One call, one set of weather requests, and the browser never sends the route back. If a real plan takes over 8 seconds, a separate endpoint is proposed again |
| 4 | HERE terms, Section 3.c.iii (Step 4c) | The owner accepts the reading: drawing HERE routes over OpenStreetMap tiles is allowed | HERE data is never added to OpenStreetMap |
| 5 | Login (was Phase 6) | Not built | The brief does not ask for it |

No new package is needed. MapLibre's fill layer draws the heatmap.

## Step 5a: Research and the corridor grid

### What was built

In `backend/apps/trips/` (nothing on the front end yet):

| File | Job |
| --- | --- |
| `domain/corridor.py` | `corridor_grid()`: square cells whose centers lie within 25 miles of any route. It returns a `CorridorGrid` (cell size and centers), or `None` when the trip is too long |
| `domain/geo.py` | New `distance_to_segment_miles()`: shortest distance from a point to a straight piece of line |
| `tests/unit/test_corridor.py` | 9 tests: cell count, corridor width, overlapping routes, grid order, larger cells, the upper limit, a one-point line, no lines, size order |
| `tests/unit/test_geo.py` | 3 tests for the new distance |
| `tests/integration/test_recorded_corridor.py` | 1 test: the recorded Chicago to Denver routes fit the limit at 0.5 degrees |

Tests: 13 new on the back end (244 in all).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `domain/geo.py`, `distance_to_segment_miles` | The one measurement the grid uses |
| 2 | `domain/corridor.py`, the constants at the top | The numbers this step chose, and why |
| 3 | `domain/corridor.py`, `corridor_grid` -> `_cells_near` -> `_candidate_cells` | How cells are found, and where the work stops early |
| 4 | `tests/unit/test_corridor.py` | What "in the corridor" means, with numbers |
| 5 | `tests/integration/test_recorded_corridor.py` | The real trip, and why 0.5 degrees is chosen for it |

### How the grid is made

```
corridor_grid(route lines)
  simplify each line (1 mile tolerance)     7,609 and 9,983 points -> 59 and 83
  for size in 0.25, 0.5, 1.0 degrees        finest first
     for each piece of line
        candidate cells: centers inside the piece's box, widened by 25 miles
        keep a cell if its center is within 25 miles of the piece
        more than 250 cells? stop: this size is too fine
     fits -> CorridorGrid(size, centers south to north, then west to east)
  no size fits -> None
```

- A cell is a square on a fixed grid: row `floor(lat / size)` and column `floor(lng / size)`. Its center is `(row + 0.5) * size`. Two routes near the same cell find the same row and column, so a set keeps it once.
- The cells are squares in degrees, not in miles. At 40 degrees north, a 0.5-degree cell is 34.5 miles tall and 26.5 miles wide.

### What the docs taught us

**Open-Meteo** (pricing page, terms, and the maintainer on GitHub):

| Finding | Source | Decision |
| --- | --- | --- |
| Free limits: 600 calls a minute, 5,000 an hour, 10,000 a day, per IP address | Terms | Cells are capped (below) |
| Several locations in one request multiply the cost: each location is at least 1 call | Maintainer, GitHub issue #1295 (April 2025). The pricing page does not say it | Each cell costs one call, like each checkpoint |
| Over 10 variables or over 2 weeks counts as more than 1 call | Pricing page | We use 5 variables and about 2 days (49 hours, or the trip if it is longer): 1 call per location |
| Up to 1,000 locations per request | Maintainer, issue #1295 | We send 50 per request (Step 2b) |
| 49 hours are asked with `start_hour` and `end_hour` | Docs; both ends are included (seen in Step 2b) | The adapter already does this |

**MapLibre** (style spec and API docs), for Step 5c:

| Finding | Decision |
| --- | --- |
| `fill-color` accepts data expressions; `match` accepts number labels, and falls back when nothing matches | One property per hour, `h0` to `h48`, holding a level number |
| `get` returns null for a missing property. The docs do not say what `match` does with null; it should take the fallback, because null is neither a number nor a string | The fallback is the Unknown color. Step 5c confirmed it in MapLibre's source |
| `fill-color` animates changes, 300 ms by default | `fill-color-transition` will be 0, so the slider feels instant. Step 5c found this is not needed: MapLibre skips the animation when the color reads data |
| `addLayer(layer, beforeId)` draws the new layer beneath `beforeId` | The heatmap goes beneath `plan-routes-other` |
| Visibility is the `visibility` layout property, set with `setLayoutProperty` | Used for "Show heatmap" |
| The docs do not say that arrays in GeoJSON properties become strings | Separate `h0` to `h48` properties anyway, as decided |

### Checked against the real recorded routes

The 2 recorded Chicago to Denver routes (1,005 and 1,117 miles):

| Cell size | Cells | Fits under 250? |
| --- | --- | --- |
| 0.25 degrees | 439 | No |
| 0.5 degrees | 113 | Yes: chosen |
| 1.0 degree | 24 | Yes |

Making the grid took 61 ms. Checkpoints for the same 2 routes: 213 at every 10 miles, 86 at every 25, 44 at every 50.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Sizes 0.25, 0.5 and 1.0 degrees; the finest that fits is used | A short trip gets a fine heatmap; a long one stays under the call limit | Cell size changes from trip to trip. The answer says which size was used |
| At most 250 cells | Cells and checkpoints share the 600-a-minute limit. Chicago to Denver at every 10 miles needs 425 calls (measured in Step 5b) | Only about 1 plan a minute at every 10 miles (see "Not verified yet") |
| Corridor 25 miles each side of every route | Shows weather beside the road too, so the slider shows storms coming in | A wider corridor needs more cells, and more calls |
| A cell is in when its center is within 25 miles | One simple rule, easy to test | A cell may stick out past 25 miles, or be left out while its corner is close |
| Simplify each route to 1 mile first | 17,592 points become 142; the grid takes 61 ms | The corridor's edge may move by up to 1 mile |
| `None` when even 1.0 degree has too many cells | Never send a part of the corridor as if it were all of it | A very long trip gets no heatmap (with a note, Step 5b) |
| Squares in degrees, not miles | Simple to find and to draw: the front end makes a square from a center and a size | Cells are narrower east to west than north to south |
| Distance from a flattened line | Route pieces are straight in degrees, so flattening keeps them straight | Under 1% error at US latitudes within 25 miles |

### How to run and verify

From `backend/`: `ruff check .`, `ruff format --check .`, `mypy`, `pytest` (expect 244 passed).

### Not verified yet

- The call cost of several locations in one request comes from the maintainer's comment, not from the pricing page. Open-Meteo shows no usage counter for free users, so it cannot be measured.
- A 10-mile plan with a heatmap needs about 490 calls (Step 5b measured 425). Two plans within one minute may get 429 (too many requests). This was true before Phase 5 too: a coast-to-coast trip at every 10 miles may need over 600 calls for its checkpoints alone. Measured in Step 5b; a fix (such as a weather cache) is the owner's decision. The owner asked for one: Step 5e. A new corridor now costs 364 calls; the same corridor again within the hour costs none.
- Trips that cross the 180-degree line are not handled. Routes are in the US.

## Step 5b: Weather for every cell and hour, inside the plan answer

### What was built

| File | Job |
| --- | --- |
| `domain/heatmap.py` | `Heatmap` and `HeatmapCell` (frozen values), `HEATMAP_LAST_HOUR = 48`, and `heatmap_moments()`: the departure, then every hour up to hour 48 |
| `services/trip_planner.py` | Makes the corridor grid; asks weather for checkpoints and cells in one request set; scores each cell for 49 hours; adds a note when there is no heatmap. `max_heatmap_cells` can be passed in (tests use it) |
| `api/serializers.py` | `HeatmapSerializer`: each hour is a number that points into `levels` |
| `tests/unit/test_trip_planner.py` | 6 new tests: the window, the cells, levels by hour and by load, hours past the forecast, no heatmap |
| `tests/integration/test_trips_api.py` | 2 new tests: the JSON shape, and `null` with a note |
| front end `trip-planner/lib/schemas.ts`, `types.ts`, `index.ts` | The heatmap's Zod schema, and the `Heatmap` and `HeatmapCell` types |
| front end `trip-planner/lib/fixtures/tripPlan.json` | Made again with the 4a recipe: only `heatmap` was added |
| front end `route-map/lib/fixtures/testPlan.ts` | `heatmap: null`; the map's heatmap tests come in 5c |

Tests: back end 8 new (252 in all); front end 4 new (136 in all).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `domain/heatmap.py` | The values the heatmap is made of |
| 2 | `services/trip_planner.py`: `plan` -> `_forecasts` -> `_heatmap` -> `_risk` | Where the grid, the weather window and the scoring meet |
| 3 | `api/serializers.py`: `HeatmapSerializer` | How 6,000 levels stay small in JSON |
| 4 | `tests/unit/test_trip_planner.py`, the heatmap tests at the end | What each hour means, with numbers |
| 5 | front end `trip-planner/lib/schemas.ts`: `heatmapSchema`, then its tests | What the browser accepts |

### Request flow

```
TripPlanner.plan()
  routes -> checkpoints for each route (as before)
  corridor_grid(route lines)                           Step 5a: cells, or None
  _forecasts(checkpoints, cell centers, departure)     ONE ForecastRequest for both
     window: [departure, max(departure + 48 h, last arrival)]
     -> OpenMeteoWeatherProvider: 50 points per request, one after another
  checkpoints: reading_at(ETA)              -> RiskEvaluator(load) -> summaries, ranking
  _heatmap: each cell, hours 0 to 48:
            reading_at(departure + N hours) -> RiskEvaluator(load).level
  no grid -> heatmap None, and a note
TripPlanSerializer -> "heatmap": {...}
```

Hour N uses the same hour rule as a checkpoint (Step 2b). A departure at 06:20 reads hour 0's wind from 06:00 and its rain, snow and gusts from 07:00.

### Response

New in the plan answer (a real cell near Denver):

```json
"heatmap": {
  "start_utc": "2026-12-14T12:00:00Z",
  "hour_count": 49,
  "cell_size_deg": 0.5,
  "levels": ["low", "moderate", "high", "severe", "no_travel", "unknown"],
  "cells": [
    {"lat": 39.25, "lng": -104.25, "hours": [0, 0, 0, "... 49 numbers", 1, 1, 1]}
  ]
}
```

- `hours[N]` is the risk at departure + N hours, as a position in `levels`: 0 is Low, 1 is Moderate.
- `lat` and `lng` are the cell's center. The square reaches `cell_size_deg / 2` to each side.
- `heatmap` is `null` when even 1.0-degree cells are too many. `notes` then says "The trip is too long for the weather heatmap, so it is not shown."

### Measured with real calls

Chicago to Denver, 34,000 lb, leaving 14 Dec 06:00 CST. Real HERE and Open-Meteo, through `TripPlanner` and `TripPlanSerializer`, from a script in the scratchpad (outside the repo):

| | Every 25 miles | Every 10 miles |
| --- | --- | --- |
| Whole plan | 3.85 s | 4.68 s |
| HERE: requests (time) | 3 (1.6 s) | 3 (1.7 s) |
| Open-Meteo: requests (time) | 5 (1.9 s) | 9 (2.4 s) |
| Locations sent to Open-Meteo (= calls counted) | 244 (123 checkpoints + 121 cells) | 425 (304 + 121) |
| Heatmap | 121 cells of 0.5 degrees | the same |
| Making the JSON | 164 ms | 282 ms |
| JSON size | 121 KB (29 KB with gzip) | 167 KB (34 KB with gzip) |
| Of which the heatmap | 16 KB | 16 KB |

Both answers passed the front end's Zod schema (in a temporary test, deleted afterwards). The weather that night: 5,890 cell-hours Low, 37 Moderate, 2 High.

| Finding | Decision |
| --- | --- |
| Under the 8-second target at every interval | The heatmap stays inside the plan answer (decision 3) |
| A 10-mile plan counts about 425 Open-Meteo calls: 1 plan a minute, about 23 a day | Reported to the owner, who asked for a weather cache: built in Step 5e |
| Django sends JSON without compression: 167 KB instead of 34 KB | Compression belongs to hosting (Phase 7); reported to the owner |
| The heatmap is only 16 KB of the answer; route lines and checkpoints are most of it | Level numbers were worth it; nothing more to shrink here |

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Hours as numbers that point into `levels` | 5,929 values: `"no_travel"` is 11 characters, `4` is 1 | The front end looks each number up in `levels` |
| `levels` sent in the answer | The front end never guesses the order | About 60 bytes |
| Plain dictionaries in `get_cells` | A DRF field for each of 6,000 values would be slow | Not a nested serializer like the rest |
| Checkpoints and cells in one request set | One time window, shared points asked once, no second round trip | The window is at least 49 hours, even for a 1-hour trip |
| The same `RiskEvaluator` and load as the checkpoints | A color means the same everywhere on the map | The heatmap changes with the load, as decided |
| Hour 0 is the exact departure, not a whole hour | The slider shows what the driver will meet, by the same hour rule as checkpoints | Labels such as 06:20, 07:20 |
| No heatmap, with a note, rather than an error | Routes and the recommendation still work for a very long trip | |
| `max_heatmap_cells` in the constructor | Tests can make "too long" happen without a 3,000-mile route | One more argument |

### Test it yourself in Postman

Send the Step 3c request. Look at `heatmap`: `hour_count` is 49, every `hours` list has 49 numbers, and `start_utc` equals `departure_utc`.

### How to run and verify

From `backend/`: `ruff check .`, `ruff format --check .`, `mypy`, `pytest` (expect 252 passed).

From `frontend/`: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test` (expect 136 passed), `npm run build`.

### Not verified yet

- Two 10-mile plans within one minute (about 850 calls against 600) were not tried, to spare the limit. Expected: 429, retries, then a 503 "rate limited" error. Since Step 5e the same trip twice costs 364 calls; two trips on new corridors still need about 730.
- Timing on the hosted server (Phase 7). Its CPU and location differ.
- No real trip was too long for a heatmap; that case is covered by tests with fakes.
- The heatmap is not on the map yet. Step 5c adds the map layer; Step 5d connects it to the screen.

## Step 5c: The heatmap layer on the map

### What was built

In `frontend/src/features/route-map/` (nothing on the back end):

| File | Job |
| --- | --- |
| `lib/heatmapFeatures.ts` | `heatmapFeatures()`: each cell becomes a GeoJSON square with `h0` to `h48`, its level number for each hour. `hourProperty()` gives the name |
| `lib/heatmapLayers.ts` | The source and layer ids, `heatmapLayer()` (one fill layer), and `heatmapColor(levels, hour)`: the color rule for one hour |
| `lib/HeatmapLayer.ts` | A class like `RoutePlanLayer`: adds the source and the layer beneath the routes; `setHeatmap`, `setHour`, `setVisible`, `destroy` |
| `lib/MapController.ts` | `showHeatmap`, `setHeatmapHour` and `setHeatmapVisible`. It remembers all three until the map loads |
| `palette.ts` | `HEATMAP_OPACITY = 0.35` (PLACEHOLDER). The squares reuse `RISK_COLORS` |
| `lib/fixtures/testPlan.ts` | `twoCellHeatmap()`: 2 cells whose levels change at hours 24 and 40. The test plan now carries it |
| Tests | `heatmapFeatures.test.ts` (4), `heatmapLayers.test.ts` (4), `HeatmapLayer.test.ts` (7), `MapController.test.ts` (5 new) |

Tests: 20 new on the front end (156 in all). Back end unchanged (252).

Nothing on the screen changes yet. In Step 5d the screen hands the heatmap, the hour and "Show heatmap" to the map.

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `lib/heatmapFeatures.ts` | How a cell becomes a square that holds 49 hours |
| 2 | `lib/heatmapLayers.ts`: `heatmapColor` | How one hour picks a color for every square |
| 3 | `lib/HeatmapLayer.ts` | Where the layer sits, and why a new hour is cheap |
| 4 | `lib/MapController.ts`: `addLayers`, then the three heatmap methods | The order the layers are made in; what is remembered before the map loads |
| 5 | `lib/HeatmapLayer.test.ts` | The once-a-frame rule, step by step |

### How a new hour reaches the map

```
MapController.setHeatmapHour(30)       remembers 30 (for a map that loads later)
  -> HeatmapLayer.setHour(30)          remembers 30; asks for the next frame, unless already asked
next frame:
  -> map.setPaintProperty('heatmap-cells', 'fill-color',
       ['match', ['get', 'h30'], 0, Low color, 1, Moderate color, ..., Unknown color])
  -> MapLibre lays out the heatmap's tiles again in its worker, from the squares it already holds
```

`setData` runs only when a new heatmap arrives (a new plan). An hour never sends the squares again.

### What MapLibre's source taught us

Read in the installed MapLibre 6.22.0 (`node_modules/maplibre-gl/dist/maplibre-gl-dev.mjs`):

| Finding | Where | Decision |
| --- | --- | --- |
| A color that reads data is never animated: the new value is used at once | `TransitioningPropertyValue.possiblyEvaluate` | No `fill-color-transition`. Step 5a planned one; it would do nothing |
| A new rule that reads data makes the layer's source lay out its tiles again (`"reload"`) | `StyleLayer.setPaintProperty`, `Style._updateLayer` | The heatmap has its own source, so a new hour never touches the routes. At most one new rule per frame |
| The same rule twice is skipped | `Style.setPaintProperty` (`deepEqual`) | A repeated hour costs nothing |
| `match` given another type (null, from `get` of a missing hour) uses its last value | `Match.evaluate` | Settles the open point from 5a: a missing hour is Unknown |

A temporary test also ran our real rule through MapLibre's own parser (`@maplibre/maplibre-gl-style-spec`, installed with MapLibre). Each hour picked the right color. A missing hour and a number with no level gave Unknown. A style with the layer and the squares was valid. The test was deleted after the run; our code does not import that package.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Swap the color rule, not the data | The squares go to MapLibre's worker once per plan | MapLibre still lays out the heatmap's tiles again for each hour, from the data it holds |
| At most one new rule per frame (`requestAnimationFrame`), with the latest hour | A fast slider asks for many hours within one frame; only the last can be seen | The new color appears one frame later |
| `setHeatmap` also waits for the frame | One path for every color change | The first color appears one frame after the data is sent |
| Its own source, apart from the routes | A new hour lays out only the squares again | One more source |
| Beneath `plan-routes-other`, so made after `RoutePlanLayer` | Route lines and dots stay on top, and clickable | The squares cover the base map's roads and names; at 0.35 opacity these still show |
| Colors from `RISK_COLORS` | A square and a dot with the same level match, and one legend explains both | A dot on a square of its own color stands out only by its white ring |
| Unknown for a missing hour or a number with no level | Never shows a level the answer did not give | A wrong hour shows grey, not an error |
| `destroy` cancels a waiting frame | Strict Mode removes the map; a late frame would touch a removed map | |
| `requestAnimationFrame` faked in tests with `vi.stubGlobal` | Tests run in Node, which has no frames; the class keeps a simple constructor | Tests run the frame by hand |

### How to run and verify

From `frontend/`: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test` (expect 156 passed), `npm run build`.

From `backend/`: `ruff check .`, `ruff format --check .`, `mypy`, `pytest` (expect 252 passed; nothing changed).

### Not verified yet

- Nothing has been drawn in a real browser: the screen connects the heatmap in Step 5d. The browser check is in Step 5d's list.
- How long MapLibre takes to lay out 250 squares again for one hour. Also in Step 5d's list.

## Step 5d: The slider, and the heatmap on the screen

### What was built

| File | Job |
| --- | --- |
| `features/heatmap/lib/HeatmapHour.ts` | A small class that holds the slider's hour outside React state: `get`, `set`, `subscribe` |
| `features/heatmap/lib/hourLabel.ts` | `formatHourLabel()`: "Mon, Dec 14, 11:00 CST (+5 h)", the time in the trip's zone plus the hours since departure |
| `features/heatmap/hooks/useHeatmapHour.ts` | `useHeatmapHour(heatmap)`: one `HeatmapHour` per heatmap, so a new plan starts at hour 0. `useHourValue(hour)`: reads it for the slider |
| `features/heatmap/components/HeatmapControls.tsx` (+ `.module.css`, PLACEHOLDER) | "Show heatmap" checkbox, a native `<input type="range">` from 0 to 48 in steps of 1, with `aria-valuetext`, and the time as text |
| `features/heatmap/index.ts` | Public API: `HeatmapControls`, `useHeatmapHour`, type `HeatmapHour` |
| `features/route-map/hooks/useHeatmapOnMap.ts` | Effects: the heatmap, the hour (by listening, not by rendering) and the visibility reach `MapController` |
| `features/route-map/types.ts` | `HourSource`: what the map needs of an hour (`get`, `subscribe`), so route-map never imports the heatmap feature |
| `features/route-map/components/RouteMap.tsx` | New props `heatmapHour` and `heatmapVisible` |
| `features/route-map/components/RiskLegend.tsx` | Title "Risk level": the legend now explains the dots and the squares |
| `features/trip-planner/index.ts` | Exports `formatTimeIn`, so the slider writes times as the rest of the plan does |
| `app/TripPlannerScreen.tsx` | Holds the hour (`useHeatmapHour`) and "Show heatmap" (React state, on by default); shows the controls when the plan has a heatmap |
| Tests | `HeatmapHour.test.ts` (4), `hourLabel.test.ts` (4), `HeatmapControls.test.tsx` (5) |

Tests: 13 new on the front end (169 in all). Back end unchanged (252).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `app/TripPlannerScreen.tsx` | Where the hour lives, and who gets it |
| 2 | `features/heatmap/lib/HeatmapHour.ts` | Why the hour is not React state |
| 3 | `features/heatmap/hooks/useHeatmapHour.ts` | A new plan starts at hour 0, without an effect |
| 4 | `features/heatmap/components/HeatmapControls.tsx`, then `lib/hourLabel.ts` | The slider, its label and what a screen reader hears |
| 5 | `features/route-map/hooks/useHeatmapOnMap.ts` | How the hour reaches the map without a render |
| 6 | Step 5c's `HeatmapLayer.ts` | What the map does with it |

### What happens when the driver drags the slider

```
<input type="range"> onChange
  -> HeatmapHour.set(17)                  same hour? nothing happens
       -> listener from useHourValue      React renders HeatmapControls only:
                                          value 17, "Mon, Dec 14, 23:00 CST (+17 h)"
       -> listener from useHeatmapOnMap   MapController.setHeatmapHour(17)
                                          -> HeatmapLayer: next frame, one new color rule (Step 5c)
TripPlannerScreen, TripForm, RouteSummaries and RouteMap do not render again.
```

A new plan: `useHeatmapHour` makes a new `HeatmapHour` (hour 0). The controls and the map's effect pick up the new one; the map clears the old squares and draws the new ones once.

"Show heatmap": React state in the screen. A click renders the screen once and calls `setHeatmapVisible`; while hidden, the slider is turned off.

### Accessibility

- A native range input: arrow keys move one hour; Home and End jump to hour 0 and hour 48; touch and screen readers work without extra code.
- `aria-valuetext` gives the time, not the number: a screen reader says "Mon, Dec 14, 11:00 CST (+5 h)", not "5".
- The visible time is a plain paragraph, not a live region, so a screen reader does not say each time twice.
- The colors are explained in words by the legend on the map; the level of a single square is not given in words (see "Not verified yet").

### Measured

In Node, with the real Chicago to Denver answer from Step 5b (121 cells of 0.5 degrees, 10-mile plan):

| What | Time | Size |
| --- | --- | --- |
| Make the squares (`heatmapFeatures`), once per plan | 1.3 ms | 61.5 KB of GeoJSON |
| The same for 250 cells, the most allowed | 2.4 ms | 130 KB |
| One hour's color rule (`heatmapColor`) | about 0.001 ms | |

Build: the app's JavaScript is 311.24 kB (96.75 kB with gzip). Steps 5c and 5d together added 3.8 kB (1.0 kB with gzip). MapLibre is unchanged.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| The hour lives in the screen, but in a `HeatmapHour`, not in React state | The brief asks for both: the hour in the screen, and only the slider renders again. React state in the screen would render the form, the summaries and the map on every step | One small class, and a pattern to learn (the same as `MapController`'s status) |
| The map listens to the hour (`subscribe`) inside an effect | No render per hour; the effect still ties the listener to the map's life | The hour reaches the map outside React's usual props |
| `HourSource` in route-map instead of importing `HeatmapHour` | route-map depends only on trip-planner, as before | Two names for one shape |
| A new `HeatmapHour` per heatmap, made while rendering | A new plan starts at hour 0, as a new plan starts on its recommended route; no effect, so no frame with the old hour | The pattern ("state that follows a prop") is less known than an effect |
| "Show heatmap" as React state, kept across plans | A click, not a drag; a choice the driver keeps | The screen renders once per click |
| Slider off while the heatmap is hidden | Moving it would change nothing on screen | The driver turns the heatmap on first |
| Controls only when the plan has a heatmap | A too-long trip has none; the plan's notes say why | |
| Time labels through `formatTimeIn` | The same format and zone as every ETA | |
| Native range input, no package | Keyboard, touch and screen readers for free; the brief allows no new package | Its look is the browser's until the owner designs it |

### How to run and verify

From `frontend/`: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test` (expect 169 passed), `npm run build`.

From `backend/`: `ruff check .`, `ruff format --check .`, `mypy`, `pytest` (expect 252 passed; nothing changed).

In the browser (back end on port 8000, `npm run dev`):

1. Plan Chicago, IL to Denver, CO. The side panel shows "Weather heatmap"; squares appear under the routes.
2. Drag the slider from 0 to 48. The time text follows; the squares change color; routes, dots and popups still work.
3. Use the arrow keys, Home and End on the slider.
4. Untick "Show heatmap": the squares go and the slider turns off. Tick it again.
5. Plan another trip: the slider is back at hour 0.
6. Chrome DevTools, Performance panel: record while dragging. Frames should stay near 16 ms; scripting per frame should be small.

### Not verified yet

- **No real browser was used in this step.** The steps above (drawing, smoothness, the time MapLibre takes per hour) were not run by Claude: it has no browser here. The owner runs them, or allows a later step to.
- A single square's level is shown only by color; the legend names the colors. A click on a square that says its level and time is not built (the brief does not ask for it).
- Squares cover the base map's place names (at 0.35 opacity). The owner may change the opacity in `palette.ts`.

## Step 5e: Weather cache

A 10-mile plan sent about 425 locations to Open-Meteo (Step 5b), and each location counts as one call. The free limit is 600 calls a minute and 10,000 a day. During Step 5d the owner asked for a small cache.

### The owner's decisions (13 Dec 2026)

The owner's rules:

| # | Question | Decision |
| --- | --- | --- |
| 1 | Key | Latitude and longitude rounded to 0.1 degree (about 7 miles). Nearby points, and the stretches the 3 routes share, use one entry |
| 2 | Value | The point's whole hourly forecast, so every ETA and every slider hour reads from it |
| 3 | Expiry | 1 hour |
| 4 | Storage | Django's file-based cache. No Redis |
| 5 | Before calling Open-Meteo | Ask only for the points missing from the cache |
| 6 | Login (Phase 6) | Still not built |

Follow-ups the owner agreed to before any code:

| # | Question | Decision | Why |
| --- | --- | --- | --- |
| 7 | How many hours does an entry keep? | 10 days from the current hour | A later plan within the hour must find all its hours: departure up to 7 days ahead, plus 48 slider hours. Up to 2 weeks is still 1 call per location |
| 8 | Where is the weather asked? | At the rounded point: the center of the 0.1-degree cell | An entry is then the same whichever plan asked first |
| 9 | Where does the cache sit? | A `CachedWeatherProvider` wrapped around the Open-Meteo adapter | The planner and the adapter do not change |
| 10 | How many entries? | At most 2,000 | Django's default of 300 is less than one plan (364 cells, below). More files make every write slower (measured below) |
| 11 | Real checks | 1 location for 10 days; then the 10-mile Chicago to Denver plan twice | |

### What was built

In `backend/` (nothing on the front end):

| File | Job |
| --- | --- |
| `apps/trips/providers/cached_weather.py` | `CachedWeatherProvider`: a `WeatherProvider` that wraps another one. It finds each point's 0.1-degree cell in the cache, asks the inner provider only for the missing cells (at their centers, for 10 days), keeps them for 1 hour, and gives each point the hours it asked for. Also `grid_cell`, `cell_center`, `cache_key` |
| `config/settings/base.py` | `CACHES`. `"weather"` is a `FileBasedCache` in `backend/.cache/weather` with `MAX_ENTRIES` 2,000. `"default"` is Django's own in-memory default; Django needs one, and nothing uses it |
| `apps/trips/api/dependencies.py` | Wraps `OpenMeteoWeatherProvider` in `CachedWeatherProvider(..., caches["weather"])` |
| `apps/trips/services/trip_planner.py` | Docstring only: the cache answers what it can |
| `.gitignore` | `.cache/`: cache files never reach git |
| `apps/trips/tests/unit/test_cached_weather.py` | 12 tests: rounding; cell centers over the whole window; each point gets its cell's hours; a later plan within the hour comes from the cache; one cell is asked once; only missing cells are asked; a forecast that ends too soon is asked again; 1-hour expiry; an entry in another shape counts as missing; a broken cache never breaks the plan; no points, no request; Django's real file cache |

Tests: 12 new on the back end (264 in all). Front end unchanged (169).

The planner's logic, the Open-Meteo adapter, the API answer and the front end did not change.

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `providers/cached_weather.py`: the docstring and the constants | The owner's rules, and the numbers chosen |
| 2 | `CachedWeatherProvider.hourly_forecasts` | The whole flow in 20 lines |
| 3 | `_cached`, then `_fetch` | When an entry counts; which window is asked and stored |
| 4 | `_encode` and `_decode` | What one entry holds on disk |
| 5 | `api/dependencies.py`, then `CACHES` in `config/settings/base.py` | Where the cache is plugged in, and its size |
| 6 | `tests/unit/test_cached_weather.py` | Each rule, with numbers |

### Request flow

```
TripPlanner._forecasts -> ONE ForecastRequest: checkpoints + cells, [departure, end]
  CachedWeatherProvider.hourly_forecasts
     each point -> its 0.1-degree cell          41.87, -87.62 -> cell 41.9, -87.6
     two points in one cell -> the cell once
     cache.get_many(["forecast:v1:419:-876", ...])
        an entry counts only if its hours cover [departure hour, end hour]
     missing cells -> OpenMeteoWeatherProvider: cell centers,
                      [this hour, this hour + 10 days], 50 per request
                   -> cache.set_many(..., timeout 1 hour)
     each point <- its cell's hours, cut to the hours asked
  log: weather_cache points=425 cells=364 cached=0 fetched=364
```

- The hours are cut with the same rule the adapter sends to Open-Meteo (`nearest_hour` for the start, `hour_at_or_after` for the end). So the planner gets the hours it would get without the cache.
- If the cache cannot be read or written, the error is logged (`weather_cache read_failed` or `write_failed`) and the weather is asked from Open-Meteo. The cache can make a plan faster, never fail it.

### What the docs and Django's source taught us

**Open-Meteo** (docs and pricing page):

| Finding | Decision |
| --- | --- |
| Up to 10 variables and up to 2 weeks is 1 call per location | 10 days of our 5 variables: still 1 call per location |
| `forecast_days` reaches 16 days. The docs do not say how far `start_hour` and `end_hour` reach | One real call for 10 days returned all 241 hours, none missing |
| The GFS model behind US forecasts is updated every hour | Entries expire after 1 hour |

**Django's file cache** (the installed source, `django/core/cache/backends/filebased.py`):

| Finding | Decision |
| --- | --- |
| `MAX_ENTRIES` is 300 by default. At the limit, Django deletes a random third of the files, expired or not (`CULL_FREQUENCY` 3) | 2,000 entries: room for about 5 corridors like Chicago to Denver |
| Before every write, Django lists the whole folder | Keep the folder small. Measured below |
| `get_many` and `set_many` are loops of single reads and writes | Nothing to gain from batching; one file per cell |
| A write goes to a temporary file, which is then moved into place | A reader never sees half an entry |
| An expired file is deleted only when it is read, or when the folder is full | Old files can stay on disk; the limit caps them |
| Values are stored with `pickle` | Whoever can write to the folder could run code on the server. The folder is the back end's own, outside anything the web server serves. Entries hold plain numbers, not our classes |
| `manage.py check` opens every cache, which makes the folder | `backend/.cache/` is in `.gitignore` |

### Measured

**Locally** (Windows, no network), with scripts in the scratchpad (outside the repo):

| What | Time |
| --- | --- |
| Write 425 entries into an empty folder | 0.65 s |
| The same, with 2,000 files already there | 2.69 s |
| The same, with 5,000 files already there | 5.63 s |
| Read the 425 entries, the first time after writing them | about 1.8 s (Windows opening new files; likely the virus scanner) |
| Read them again | 0.05 s |
| Turn 425 entries back into forecasts | 16 ms |
| One entry on disk | about 2.4 KB |

**Real calls** (approved by the owner). Chicago to Denver, every 10 miles, 34,000 lb, leaving 14 Dec 06:00 CST. Real HERE and Open-Meteo, through `TripPlanner` with the cache in a scratchpad folder:

| | Plan 1 (empty cache) | Plan 2, right after | Step 5b (no cache) |
| --- | --- | --- | --- |
| Whole plan | 5.78 s | 2.95 s | 4.68 s |
| HERE: requests (time) | 3 (1.8 s) | 3 (1.2 s) | 3 (1.7 s) |
| Open-Meteo: requests (time) | 8 (3.0 s) | 0 | 9 (2.4 s) |
| Locations sent (= calls counted) | 364 | 0 | 425 |
| Cache log | `cached=0 fetched=364` | `cached=364 fetched=0` | |

Both plans gave the same risk levels, for every checkpoint and every heatmap hour. Afterwards the folder held 364 files (760 KB).

What the numbers say:

- Rounding saves 61 of 425 locations (14%): the routes share stretches, and nearby checkpoints share a cell.
- The first plan on a corridor is about 1 second slower: it asks for 10 days instead of about 2.
- A repeat plan within the hour makes no Open-Meteo calls. Reading the same 364 files again offline took 0.03 s. So most of plan 2's time outside HERE (about 1.5 s) was Windows opening newly written files for the first time.

| Open-Meteo calls | Before | With the cache |
| --- | --- | --- |
| A 10-mile plan on a new corridor | 425 | 364 |
| The same corridor again within the hour | 425 | 0 |
| New-corridor 10-mile plans a day (10,000 calls) | about 23 | about 27 |

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| A wrapper around any `WeatherProvider` | The planner and the Open-Meteo adapter stay as they were. Only `dependencies.py` knows about the cache | One more class between the planner and Open-Meteo |
| Weather asked at the cell's center, not at the point | An entry is the same whichever plan asked first | A point's weather comes from up to about 5 miles away |
| 10 days kept, from the current hour | Covers a departure up to 7 days ahead plus 48 slider hours, and trips of up to about 3 days, still at 1 call per location | The first plan on a corridor downloads 241 hours instead of about 49: about 1 s slower |
| An entry counts only if it covers every hour asked | Never mixes cached and missing hours | A trip ending more than 10 days ahead is asked again each time (the window grows to fit it) |
| Expires after 1 hour | The owner's rule; GFS is updated every hour | A plan may use a forecast up to 1 hour old |
| File cache, at most 2,000 entries | No Redis and no database table; every process on one server shares it | Writes slow down as the folder grows (2.7 s for 425 at 2,000 files). A full folder loses a random third |
| Stored as plain numbers, under the key prefix `forecast:v1` | Renaming a class never breaks an entry. A new shape gets a new prefix, and old entries are ignored | Code to encode and decode (16 ms for 425 entries) |
| A broken or odd entry counts as missing; cache errors are logged, never raised | The cache can only make a plan faster | A broken cache quietly costs calls; the log shows it |
| The clock is passed to the constructor | Tests fix "now" | One more argument |

### How to run and verify

From `backend/`: `ruff check .`, `ruff format --check .`, `mypy`, `pytest` (expect 264 passed).

From `frontend/`: nothing changed (169 tests).

With the back end running, plan the same trip twice within the hour. The server log shows `weather_cache ... cached=0 fetched=364`, then `cached=364 fetched=0`. The files are in `backend/.cache/weather`; deleting that folder empties the cache.

### Not verified yet

- Several server processes writing the same entry at the same time. Django moves each finished file into place (read in its source), but this was not tried.
- Speed on the hosted server (Phase 7). These numbers are from Windows, where the first read of new files was slow; Linux may differ.
- A host whose disk is wiped on every restart or deploy starts with an empty cache. With a 1-hour expiry, little is lost. To check in Phase 7.
- A third plan was not run. From the offline read, it should take about 1.4 s.
- A trip that ends more than 10 days ahead is covered by a test, not by a real trip.

## Phase 5 summary

The brief's requirement 6, "a weather heatmap along the trip corridor with a 0–48 hour forecast slider", is built. Step 5e added a weather cache, so repeated plans stay inside Open-Meteo's free limits.

| Step | What it added | Tests added |
| --- | --- | --- |
| 5a | The corridor grid: cells within 25 miles of any route, the finest size under 250 cells | 13 back end |
| 5b | Weather for every cell and hour in the plan answer, scored with the truck's load | 8 back end, 4 front end |
| 5c | The heatmap layer: squares beneath the routes, one new color rule per hour, at most once a frame | 20 front end |
| 5d | The slider and "Show heatmap"; the hour reaches the map without React renders | 13 front end |
| 5e | A weather cache: 0.1-degree cells, 10 days kept for 1 hour, only missing cells asked of Open-Meteo | 12 back end |

Totals: back end 264 tests, front end 169.

How it fits together:

```
POST /api/trips/plan
  corridor_grid -> cells (5a)
  one weather request set for checkpoints and cells, hours 0 to 48 (5b)
     CachedWeatherProvider: the cache first, Open-Meteo for missing cells (5e)
  -> "heatmap": {start_utc, hour_count, cell_size_deg, levels, cells[{lat, lng, hours[49]}]}
browser
  Zod check (5b) -> TripPlannerScreen
     useHeatmapHour -> HeatmapControls (slider)                 (5d)
                    -> RouteMap -> useHeatmapOnMap -> MapController -> HeatmapLayer (5c, 5d)
```

What the measurements say:

| Measure | Result |
| --- | --- |
| A real plan with the heatmap, Chicago to Denver | 3.85 s (25-mile checkpoints), 4.68 s (10-mile); the target was 8 s |
| The same 10-mile plan with the cache (5e) | 5.78 s on a new corridor; 2.95 s when repeated within the hour |
| The heatmap in the answer | 16 KB of JSON |
| Open-Meteo calls for one 10-mile plan | 425 without the cache (600 a minute allowed); with it, 364 on a new corridor and 0 when repeated within the hour |
| Making the squares in the browser code | 1.3 ms, once per plan |

Open items:

- Response compression (gzip) belongs to hosting, Phase 7.
- The browser checks in Step 5d's list.
- The cache on the hosted server: speed, several processes, a disk wiped on restart (Step 5e's "Not verified yet").

## Phase 7: Hosting

The brief's deliverables include a "Hosted application". Phase 6 (login) is not built: the brief does not ask for it (the owner's decision, Phase 5).

| Step | What | Who |
| --- | --- | --- |
| 7a | Production code: gunicorn, production settings, gzip, a health check that wakes the server, `render.yaml` | Claude |
| 7b | Deploy: merge into `main`, push, the API on Render (Blueprint, secrets typed in), the web app on Firebase Hosting | The owner, with Claude's steps; Claude wrote `firebase.json` and trimmed `render.yaml` |
| 7c | Check the hosted app: compression, CORS, HTTPS, cache headers, wake-up time, plan time on the free CPU | Claude (with the owner's permission) and the owner (browser) |
| 7d | The full README, and the Phase 7 summary | Claude |

### The owner's decisions (14 Dec 2026, before any code)

| # | Question | Decision | Why |
| --- | --- | --- | --- |
| 1 | Where, and how? | Render, both services on the free plan, described in `render.yaml` (a Blueprint) | No payment method. The whole setup is one file in the repo, which a reviewer can read |
| 2 | Which WSGI server? (a new back-end package) | gunicorn 27.0.1 | Render's Django guide uses it; Django's docs say `runserver` is not for production |
| 3 | The free server sleeps; what then? | Wake it when the page opens: a small `GET /api/health`, and a line on screen while it starts | The first search or plan would otherwise fail during the minute the server takes to wake |
| 4 | Compression | Django's `GZipMiddleware` now | Built in, works on any host; Render's docs do not say whether it compresses API answers |
| 5 | (Step 7b) Where does the web app go? | Firebase Hosting, free Spark plan. The API stays on Render | The owner's choice. It replaces the front-end half of decision 1: `render.yaml` now holds only the API |

### What the docs taught us

**Render** (free plan, web services, static sites, Blueprint spec, Python and Node versions, environment variables, monorepos, outbound IPs, health checks, the Django guide):

| Finding | Decision |
| --- | --- |
| Free services need no payment method. Without one, going over the free amounts suspends the services, or new builds, for the rest of the month | Nothing here needs a card |
| A free web service has 0.1 CPU and 512 MB; it "spins down" after 15 minutes without requests, and waking "takes about one minute" | The health check wakes it (decision 3). Only 2 gunicorn workers, for the 512 MB; Step 7c measures their memory |
| Free web services have an "ephemeral filesystem", lost on every restart, redeploy or spin-down; no persistent disks | The weather cache (Step 5e) starts empty after each sleep. No SQLite on Render either |
| "Outbound IP ranges are shared across all services in the same region" | Open-Meteo's per-IP limits are shared with strangers; nothing free fixes it. The cache helps |
| Static sites are free, on a global CDN, "with Brotli compression" | The front end is a static site |
| Web services list "Brotli compression" with no detail | `GZipMiddleware` (decision 4); Step 7c checks what arrives |
| Static sites take headers in the Blueprint (`headers`: `path`, `name`, `value`); the docs do not say what `Cache-Control` they send by default | A year-long `Cache-Control` for `/assets/*`, whose file names carry a hash |
| A web service must listen on 0.0.0.0; the default port is 10000 (`PORT`) | `bind = 0.0.0.0:$PORT`, falling back to 10000 |
| `RENDER_EXTERNAL_HOSTNAME` is set for every web service, at build and at run time | `ALLOWED_HOSTS` reads it; no host name to type in |
| `generateValue: true` makes "a base64-encoded 256-bit value": 44 characters | Django's deploy check wants 50 or more (warning W009, tried locally). The owner types a longer key |
| `PYTHON_VERSION` must be a full version; new services default to 3.14.10 | `PYTHON_VERSION=3.14.10` |
| Node: `NODE_VERSION` wins over `package.json`; a range with no upper bound "always resolves to the latest release" | `NODE_VERSION=22.23.4`, the version used in development. `package.json` says `>=24` with no bound |
| With `rootDir`, commands run in that folder, and only changes under it start an automatic deploy | `rootDir: backend` and `rootDir: frontend` |
| Without a health check path, Render checks that the port accepts a TCP connection | No `healthCheckPath`: the docs do not say what `Host` header Render's own check sends, and Django refuses unknown hosts |
| While a free service wakes, "Render displays a loading page to connecting browsers"; the docs do not say what a `fetch` gets | The page keeps asking on any failure, for up to 3 minutes |

**Gunicorn** (PyPI, settings, design):

| Finding | Decision |
| --- | --- |
| 27.0.1, released 12 Nov 2026; a pure-Python wheel with no required dependencies; "Requires-Python >=3.10"; classifiers stop at 3.13 | Pinned. Python 3.14 is not listed, so Step 7c is its first real run |
| "Python WSGI HTTP Server for UNIX"; Windows is not a listed platform | It cannot run on the owner's Windows machine. Locally, `runserver` as before |
| `bind` defaults to `0.0.0.0:$PORT` when `PORT` is set; `workers` defaults to `WEB_CONCURRENCY`, else 1 | Both set in `gunicorn.conf.py`, so they never depend on what Render sets |
| `timeout` defaults to 30 seconds; a silent worker is "killed and restarted" | 60 seconds, as long as the browser waits for a plan |
| Access logging is off by default; `%(U)s` is the path "without query string", `%(M)s` the time in milliseconds | Access log on, without query strings, so typed addresses stay out of the logs |
| `gunicorn.conf.py` "will be read from the same directory where gunicorn is being run" | The file lives in `backend/`, Render's `rootDir` |

**Django and httpx**:

| Finding | Decision |
| --- | --- |
| `GZipMiddleware` goes "before any middleware that may change or use the response body"; `CommonMiddleware` sets `Content-Length` | Placed above `CommonMiddleware` |
| GZip skips answers "less than 200 bytes long", answers with a `Content-Encoding`, and browsers without `gzip` in `Accept-Encoding` | Tested: the health answer stays plain |
| Against BREACH-style attacks, Django 5.2 adds "up to 100 bytes" of random bytes to each compressed answer | Kept. The answers hold no secrets or cookies anyway |
| django-cors-headers: `CorsMiddleware` "as high as possible" | It stays first |
| httpx's docs do not say whether one `Client` may be shared by several threads | Gunicorn's sync workers: one request per process, no threads |

## Step 7a: Production code

### What was built

| File | Job |
| --- | --- |
| `backend/requirements/prod.txt` | `base.txt` plus gunicorn 27.0.1 (the only new package) |
| `backend/gunicorn.conf.py` | Port, 2 sync workers, 60-second timeout, an access log without query strings |
| `backend/config/settings/base.py` | `GZipMiddleware`, between `SecurityMiddleware` and `CommonMiddleware` |
| `backend/config/settings/prod.py` | Host names from `RENDER_EXTERNAL_HOSTNAME` and `DJANGO_ALLOWED_HOSTS` (none: fail at startup); `SECURE_SSL_REDIRECT`; 3 deploy-check warnings silenced, each with its reason |
| `backend/apps/trips/api/views.py`, `urls.py` | `HealthView`: `GET /api/health` answers `{"status": "ok"}` and calls no provider |
| `render.yaml` (repo root) | The Blueprint: the API (Python, free, `backend/`) and the front end (static, `frontend/`), versions, secrets to type in, the `/assets/*` cache header. Step 7b removed the front end (decision 5) |
| `.env.example` | How to make a 50-character secret key; `DJANGO_ALLOWED_HOSTS` is optional on Render |
| `frontend/src/features/server-status/` (new feature) | `useServerState()`: checks `/api/health` when the page opens, retries every 2 seconds for up to 3 minutes. `ServerStatusMessage`: one live-region line while the server wakes or when it cannot be reached |
| `frontend/src/app/TripPlannerScreen.tsx` | The server line at the top of the side panel |
| Tests | Back end: `test_trips_api.py` (4 new: health, gzip on, gzip off, short answers), `core/tests/test_prod_settings.py` (6). Front end: `serverState.test.ts` (8), `healthApi.test.ts` (2), `ServerStatusMessage.test.tsx` (2) |

Tests: back end 10 new (274 in all); front end 12 new (181 in all).

### Code reading order

| # | File | Why this order |
| --- | --- | --- |
| 1 | `render.yaml` | Everything Render builds and runs, in one place |
| 2 | `backend/gunicorn.conf.py` | How the API runs: port, workers, timeout, log |
| 3 | `backend/config/settings/prod.py` | What production changes, and the three silenced warnings |
| 4 | `backend/config/settings/base.py`: `MIDDLEWARE` | Where gzip sits, and why there |
| 5 | `backend/apps/trips/api/views.py`: `HealthView` | The smallest endpoint |
| 6 | `frontend/src/features/server-status/lib/serverState.ts`, then `hooks/useServerState.ts` | The four states, and the retry rule |
| 7 | `core/tests/test_prod_settings.py`, the new tests in `test_trips_api.py` | Each rule, tested |

### How a request reaches Django on Render

```
browser (https://truck-driver-1f209.web.app, from Firebase Hosting's CDN, since Step 7b)
  fetch https://truck-weather-router-api-b4u8.onrender.com/api/...
    -> Render's proxy: HTTPS ends here; X-Forwarded-Proto: https
    -> gunicorn on 0.0.0.0:$PORT, one of 2 sync workers
       -> Django (config.settings.prod)
            CorsMiddleware -> SecurityMiddleware (HTTPS redirect) -> GZipMiddleware
            -> CommonMiddleware -> view
       <- JSON, gzipped when 200 bytes or more and the browser accepts gzip
```

### How the page wakes the server

```
page opens -> TripPlannerScreen -> useServerState()
  GET /api/health (5 s time limit)
    answers {"status": "ok"}         -> ready: the line stays empty
    fails (no answer, time limit, a host page)
                                      -> waking: "Connecting to the server. After a quiet spell
                                         the free host takes about a minute to start."
                                         ask again 2 s later, until 3 minutes after the first try
    still failing after 3 minutes    -> unreachable: "The server did not answer. Reload the page..."
```

Meanwhile the driver can type: address searches and the plan go to the same server, which is waking.

### Django's deploy check

`manage.py check --deploy`, run locally with the production settings and made-up values:

| Warning | What it says | What was done |
| --- | --- | --- |
| W008 | `SECURE_SSL_REDIRECT` is not on | Turned on. The proxy's `X-Forwarded-Proto` header tells Django the request came over HTTPS |
| W002 | No `X-Frame-Options` header | Silenced: it guards HTML pages, and the API answers JSON |
| W003 | No CSRF middleware | Silenced: CSRF attacks ride on cookies, and the API has no cookies or login |
| W004 | No HSTS | Silenced: HSTS steers later browser visits to HTTPS, and nobody opens the API in a browser. Django warns that careless HSTS is hard to undo |
| W009 (with a 44-character key) | The secret key is too short | Seen only with Render's generated key, so the key is typed in instead |

With these, the check reports "no issues (3 silenced)". Render's build runs it with `--fail-level WARNING`, so a new warning stops the deploy.

### Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| A Blueprint (`render.yaml`) | The setup is code: reviewed, versioned, repeatable | Secrets are still typed into the dashboard once |
| 2 sync workers, no threads | httpx's docs say nothing about sharing a client across threads; one request per process is always safe. A second worker answers searches during a plan | Only 2 requests at once. Each worker is a full Django process in 512 MB |
| Timeout 60 s | The browser waits 60 s for a plan | A stuck request holds a worker for up to a minute |
| No migrations, no database on Render | No endpoint touches the database: pytest blocks database access, and every API test passes | Login (Phase 6) would need a real database |
| No `healthCheckPath` | Render's own check might send a `Host` that Django refuses | Render only checks that the port is open |
| The page retries the health check for 3 minutes, by time, not by count | During the wake, a try may fail at once (a host page) or only after 5 s | Up to 3 minutes of quiet background requests |
| The server line says nothing while all is well | A quick answer shows no flash | A 5-second pause before "Connecting..." when the first try hangs |
| The secret key is typed in, not generated | Render's 44 characters fail Django's check | One manual step |
| `/assets/*` kept for a year by browsers | Vite names each file by its content's hash | `index.html` follows the host's default caching. Since Step 7b that is Firebase's: `max-age=3600` |
| Node 22.23.4 on Render | The version the build and tests use in development | Updated by hand. Since Step 7b the web app is built on the owner's machine, not on Render |
| `oregon` region | Render's default; the trips are in the US | Farther from the owner, nearer most US users |

### Values typed into Render

Moved to Step 7b, which has the values that were really used.

### How to run and verify

From `backend/`: `ruff check .`, `ruff format --check .`, `mypy`, `pytest` (expect 274 passed).

From `frontend/`: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test` (expect 181 passed), `npm run build` (our code: 312.60 kB, 97.21 kB with gzip).

The build's deploy check, with made-up values (from `backend/`, Git Bash):

```
DJANGO_SETTINGS_MODULE=config.settings.prod DJANGO_SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(50))") CORS_ALLOWED_ORIGINS=https://truck-weather-router.onrender.com RENDER_EXTERNAL_HOSTNAME=truck-weather-router-api.onrender.com python manage.py check --deploy --fail-level WARNING
```

Expect "System check identified no issues (3 silenced)."

In the browser: stop the back end, start the front end (`npm run dev`). Within a few seconds the side panel says "Connecting to the server...". Start the back end: within about 2 seconds the line goes empty.

### Not verified yet

As of Step 7a. Step 7b settled some of these; see its own list.

- **Nothing has run on Render yet** (Step 7b). Gunicorn cannot run on Windows, so `gunicorn.conf.py` and gunicorn on Python 3.14 run for the first time there.
- `render.yaml` was not checked by a YAML parser (none is installed here); Render checks it when the Blueprint is created.
- What a `fetch` gets while the free server wakes, and how long the wake takes.
- Whether Render redirects plain HTTP to HTTPS before Django, and whether it sends `X-Forwarded-Proto` (the HTTPS redirect depends on it).
- Whether Render's proxy compresses answers itself, or passes Django's gzip through.
- Plan time on 0.1 CPU, memory use of 2 workers, and the weather cache on the instance's disk.
- The browser line was checked by tests and by reading; the browser check above was not run by Claude (no browser here).

## Step 7b: Deploy

The app is live (14 Dec 2026):

| Piece | Host | Address |
| --- | --- | --- |
| Web app | Firebase Hosting, Spark (free) plan, project `truck-driver-1f209` | https://truck-driver-1f209.web.app (also `.firebaseapp.com`) |
| API | Render, free web service `truck-weather-router-api` | https://truck-weather-router-api-b4u8.onrender.com |

Render added `-b4u8` to the API's name because the plain name was taken, so the address is read from the dashboard, never guessed.

### What changed in the repo

| File | Change | Why |
| --- | --- | --- |
| `render.yaml` | The front-end static service removed; comments name Firebase | Decision 5: the web app is on Firebase. Without this, the Blueprint creates a second, unused copy on Render |
| `frontend/firebase.json` (new) | `public: dist`, Firebase's default `ignore` list, a year-long `Cache-Control` for `/assets/**` | The same cache rule the Render static site had. Vite puts a content hash in every file name under `/assets/` |
| `.env.example`, `backend/config/settings/prod.py` | Comments now name Firebase, and say where the build's API address goes | So the next reader sets the right values |
| `README.md`, `docs/ARCHITECTURE.md`, `docs/ASSESSMENT.md` | Live addresses, how to deploy, the hosting diagram, the status | The docs match what runs |

No `.firebaserc`: the Firebase docs read do not show its format, so it is not written by guess. The deploy command names the project instead (`--project truck-driver-1f209`).

### What the docs taught us

**Firebase Hosting** (full-config, manage-cache, CLI):

| Finding | Decision |
| --- | --- |
| `public` "specifies which directory to deploy"; `ignore` takes `.gitignore`-style globs; the docs' default is `firebase.json`, `**/.*`, `**/node_modules/**` | `public: dist`, the default `ignore` |
| `headers`: a `source` URL pattern, matched to the request path, and a list of `key`/`value` pairs. The docs show both `"404.html"` and `"/posts/**"` forms | `"source": "/assets/**"` |
| The docs' example comment says it "Overrides the default 1 hour browser cache" | `index.html` keeps that default. Seen live: `Cache-Control: max-age=3600` |
| "If you redeploy your site's content, Firebase Hosting automatically clears all your cached content across the CDN" | No cache-clearing step after a deploy |
| The CLI "requires Node.js v18.0.0 or later"; installed with `npm install -g firebase-tools` | Node 22.23.4, as in development |

**Render Blueprints** (infrastructure-as-code):

| Finding | Decision |
| --- | --- |
| "By default, Render automatically updates affected resources every time you push Blueprint changes to your linked branch" | Pushing the trimmed `render.yaml` was enough; no manual sync |
| "removing a definition from a Blueprint file does not delete the corresponding resource" | The stray static site is deleted by hand in the dashboard |
| "If you delete a Blueprint-managed resource, Render recreates it the next time you sync your Blueprint!" | Delete it only after the sync that removed it from `render.yaml` |

### The values used

Typed into Render's dashboard (API service, **Environment**):

| Key | Value |
| --- | --- |
| `DJANGO_SECRET_KEY` | Made with `python -c "import secrets; print(secrets.token_urlsafe(50))"`; never saved in the repo or in `backend/.env` |
| `HERE_API_KEY` | The HERE key from `backend/.env` |
| `CORS_ALLOWED_ORIGINS` | `https://truck-driver-1f209.web.app,https://truck-driver-1f209.firebaseapp.com` (Firebase serves the site at both) |

On the owner's machine, for the web app's build: `frontend/.env.production.local` (gitignored) holds `VITE_API_BASE_URL=https://truck-weather-router-api-b4u8.onrender.com`.

| File | Read by `npm run dev` | Read by `npm run build` |
| --- | --- | --- |
| `frontend/.env` | Yes | Yes |
| `frontend/.env.production.local` | No | Yes |

So the Render address goes in `.env.production.local`. In `.env`, `npm run dev` would call Render too, and Render's CORS refuses `localhost`. Vite writes the address into the JS at build time: a new API address means a new build and deploy. Without it the build still passes, but the page shows an error when it opens (`config.ts`).

### The steps, in order

1. Test locally the production way: the checks, `manage.py check --deploy` with production settings, then `npm run build` and `npm run preview` (port 4173) against `runserver` with `CORS_ALLOWED_ORIGINS=http://localhost:4173`.
2. Merge `feature5/heatmap` into `main` (PR #3).
3. Render: **New** → **Blueprint** → the repo, branch `main`. Type in the three values above.
4. Push the trimmed `render.yaml` (`git pull --rebase origin main` first, because PR #3's merge commit was only on GitHub).
5. Firebase: create the project in the console (no web app registered: no Firebase SDK is used). Then `npm install -g firebase-tools`, `firebase login`.
6. From `frontend/`: `npm run build`, then `firebase deploy --only hosting --project truck-driver-1f209`.
7. Delete the stray Render static site by hand (after step 4's sync).

### What went wrong, and the fix

| What happened | Cause | Fix |
| --- | --- | --- |
| Render created a static site `truck-weather-router-egaq` as well as the API | The Blueprint read PR #3's merge commit, whose `render.yaml` still had the front end. The trimmed file was not pushed yet | Push the trimmed `render.yaml`, let Render sync, then delete the static site by hand |
| `git push` rejected ("fetch first") | PR #3 was merged on GitHub, so GitHub's `main` had a commit the local `main` lacked | `git pull --rebase origin main`, then push |
| The API's first build failed: `ImproperlyConfigured: DJANGO_SECRET_KEY must be set in production.` | The value was left empty when the Blueprint was created | Typed in under **Environment** → **Save, rebuild, and deploy**. The guard in `prod.py` did its job: it stopped the build instead of running without a key |

Both builds also showed that Python 3.14.10 and every package install on Render, and that the web app builds there with the same sizes as locally (312.60 kB, 97.21 kB gzip).

### Checked on the live app (Claude, with `curl`, 14 Dec 2026)

| Check | Result |
| --- | --- |
| API deploy | "Deploy succeeded", on commit `d2aaed2` |
| `GET /api/health` over HTTPS | `200`, `{"status":"ok"}`. Gunicorn on Python 3.14 runs |
| HTTPS redirect behind Render's proxy | No redirect loop on an HTTPS request, so Render sends `X-Forwarded-Proto: https` and `SECURE_SSL_REDIRECT` works |
| CORS, from `https://truck-driver-1f209.web.app` | `access-control-allow-origin: https://truck-driver-1f209.web.app` |
| CORS, from another site (`https://example.com`) | No `access-control-allow-origin`: the browser blocks it |
| Web app page | `200`; `index.html` has `Cache-Control: max-age=3600` |
| Main JS file | `Cache-Control: public, max-age=31536000, immutable`; `Content-Encoding: br` (Brotli, from Firebase) |
| API address inside the live JS | `https://truck-weather-router-api-b4u8.onrender.com` |

### Not verified yet

- A full trip in the browser on the live app (search, plan, 3 routes, heatmap, slider): the owner checks it. There is no browser here.
- What a `fetch` gets while the free server wakes, and how long the wake takes.
- Whether Render redirects plain `http://` to HTTPS before Django.
- Gzip on large API answers through Render's proxy: the health answer is under 200 bytes, so Django does not compress it.
- Plan time on 0.1 CPU, memory use of 2 workers, and the weather cache on the instance's disk.
- That the stray Render static site is deleted.
- After a redeploy, a returning browser may keep the old `index.html` for up to an hour (`max-age=3600`). Whether the old release's files are still served meanwhile is not stated in the docs read.
