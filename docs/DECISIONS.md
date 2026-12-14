# Decisions

The main design decisions, why they were made, and what they cost. The rules the app applies are listed in the README ("Decisions and assumptions"); this file explains the reasoning. Measurements are at the end.

## Back end

### 1. A pure domain, with providers behind interfaces

- **Problem:** the risk rules and the ranking are the core of the task. HERE and Open-Meteo are slow, rate-limited and need keys, so tests that call them would be slow and flaky.
- **Decision:** `apps/trips/domain` is pure Python; `test_architecture.py` fails the build if it imports Django or anything outside the standard library. Services get `RoutingProvider`, `GeocodingProvider` and `WeatherProvider` through their constructors. Only `api/dependencies.py` builds the HERE and Open-Meteo adapters. Adapters turn provider JSON into domain objects (meters to miles, local times to UTC), so provider field names never leave them.
- **Trade-off:** more files than a view that calls HERE directly. In return, 274 back-end tests run in about 2 seconds with no network, using fakes and recorded answers.

### 2. Risk rules as data

- **Problem:** the brief's table has shared edges (25–34, 35–44) and two strict edges ("> 1.00", "> 3.0").
- **Decision:** thresholds and load rules are frozen dataclasses in `thresholds.py` and `load_rules.py`, not `if` chains. A level starts at its threshold (`>=`); rain and snow No Travel start just above it (`>`). Values are rounded to 6 decimals before comparing, because `0.01 + 0.09` is `0.0999...` in floating point and would drop a level. The checkpoint's level is the worst of wind, rain, snow and the load rules.
- **Trade-off:** a little indirection when reading the code; every number lives in one place and the tests are table-driven.

### 3. Missing weather is Unknown, never Low

- **Problem:** a `null` from the provider could hide a storm.
- **Decision:** a missing value makes the checkpoint Unknown, unless the known values already give No Travel (nothing is worse). Unknown miles are left out of the average risk, and a route with Unknown miles ranks after routes with complete data.
- **Trade-off:** one missing value, such as `showers`, makes that hour Unknown.

### 4. Which forecast hour a checkpoint reads

- **Problem:** Open-Meteo's hourly wind is a value at the hour mark, while rain, showers, snowfall and gusts are totals or maximums over the hour before it.
- **Decision:** wind comes from the nearest hour mark; rain, snow and gusts from the hour that contains the ETA (`PointForecast.reading_at`). Rain is `rain + showers`; `precipitation` is not used because it also counts snow as water. The adapter asks for mph and inches, and rejects a reply in other units.
- **Trade-off:** one checkpoint reads two hours of data.

### 5. ETAs from HERE's own segment times

- **Problem:** distance over an average speed is wrong: city streets and interstates differ.
- **Decision:** HERE is asked for spans split at speed-limit changes. A checkpoint 40% through a span gets 40% of its travel time and the point 40% along its line. Checkpoint miles are `count × interval`, not a running sum, so float error does not build up. The sampler is pure math, so it lives in the domain.
- **Trade-off:** speed is taken as constant inside a span, and there are no rest breaks.

### 6. Ranking

- **Problem:** the brief gives the order (Severe miles, High miles, average risk, time) but not how to count miles or average risk.
- **Decision:** a route with any No Travel checkpoint is excluded, judged per checkpoint so one point always counts. Each checkpoint stands for the road halfway to its neighbors. The average risk is distance-weighted with Low 1 to Severe 4 (our choice; the brief gives no numbers). Miles are compared to 0.01 mile so float noise never decides. An optional tolerance uses fixed buckets, because "within X miles" is not transitive and would break the sort. The sort is stable, so a full tie keeps HERE's order. The reason sentence names the criterion that decided, with its numbers.
- **Trade-off:** with a 5-mile tolerance, 4.9 and 5.1 miles fall in different buckets.

### 7. Three routes through detours

- **Problem:** HERE often returns fewer routes than asked for: Chicago to Denver with `alternatives=2` gave 2.
- **Decision:** `RouteOptionsFinder` asks for a route through a point beside the midpoint of the straight line, 20% of its length away, first on the left, then on the right. A detour is kept only if it is at most 30% slower than the fastest route and shares at most 80% of its road with a route already found (points every 5 miles; within 3 miles counts as the same road). A failed detour only means fewer options. Fewer than 3 routes come with a note that says why.
- **Trade-off:** it can miss a good third road, or find none near a coast. Two roads within 3 miles of each other count as one.

### 8. Time and inputs

- **Decision:**
  - The departure is typed as local time at the origin. The back end finds the origin's zone with HERE's reverse geocode instead of trusting the browser. A local time skipped by daylight saving is refused; a repeated one uses the first.
  - Departures run from 15 minutes ago to 7 days ahead. Open-Meteo forecasts 16 days, which leaves room for a long trip and the 48-hour heatmap.
  - HERE routes on gross weight (the load plus an assumed 35,000 lb empty truck, a setting), because bridge and road limits apply to the whole truck. The risk rules use the load alone, as the brief states them.
- **Trade-off:** one extra HERE call per plan for the time zone; trips more than 7 days ahead are refused.

### 9. One plan call; checkpoints and heatmap share the weather requests

- **Problem:** the heatmap needs weather for many cells over 49 hours, on top of the checkpoints.
- **Decision:** the heatmap comes inside the `POST /api/trips/plan` answer. Checkpoints and cells go in one set of weather requests over `[departure, max(departure + 48 h, last arrival)]`, 50 points per request, with shared points asked once. Hour 0 of the slider is the departure, because a departure can be up to 7 days ahead and "now to now + 48 h" could miss the whole trip. Cells are scored with the same `RiskEvaluator` and load as the checkpoints, so a color means the same thing everywhere on the map.
- **Trade-off:** the weather window is at least 49 hours, even for a 1-hour trip. The answer carries 16 KB of heatmap.

### 10. The corridor grid

- **Problem:** Open-Meteo's free plan allows 600 calls a minute and 10,000 a day, and each location is a call.
- **Decision:** cells within 25 miles of any route, square in degrees. The grid uses the finest of 0.25, 0.5 and 1.0 degrees that needs at most 250 cells. Each route is simplified to 1 mile first (17,592 points become 142; the grid takes 61 ms). If even 1.0 degree needs too many cells, the plan has no heatmap and a note says so: part of the corridor is never shown as if it were all of it.
- **Trade-off:** the cell size changes from trip to trip, and a very long trip gets no heatmap.

### 11. Weather cache

- **Problem:** a 10-mile plan asks for about 425 locations, so only about 23 plans a day fit in the free limit.
- **Decision:** `CachedWeatherProvider` wraps any `WeatherProvider`, so the planner and the adapter did not change. The key is the point rounded to 0.1 degree (about 7 miles), and the weather is asked at the cell's center, so an entry is the same whichever plan asked first. Each entry holds 10 days from the current hour (still 1 call per location) and expires after 1 hour, as the US model updates hourly. It uses Django's file cache with at most 2,000 entries: no Redis, no database. Entries are plain numbers under a versioned key (`forecast:v1`), and a broken entry counts as missing. Cache errors are logged and never fail a plan.
- **Trade-off:** a point's weather comes from up to about 5 miles away. The first plan on a corridor is about 1 second slower. On the free host the cache lives on a disk that is wiped on every sleep.

### 12. API shape

- **Decision:**
  - Route lines are simplified to 0.01 mile (about 16 m) before sending: a 7,609-point route becomes 961 points, and three 1,000-mile routes take 107 KB instead of about 600 KB.
  - Coordinates are `[lng, lat]`, the GeoJSON order MapLibre uses.
  - Heatmap hours are indexes into a `levels` list: about 5,900 values, 1 character each.
  - Every error, even an unexpected bug, leaves as `{"error": {"code", "message", "field"}}` with the right HTTP status.
  - Answers are gzipped: a 10-mile plan goes from 167 KB to 34 KB.
  - The only renderer is JSON.
- **Trade-off:** lines can be up to 16 m off at street zoom. The answer's `[lng, lat]` order differs from the request's `{lat, lng}` objects.

## Front end

### 13. The map lives outside React

- **Problem:** the brief grades map and heatmap smoothness. Dragging a slider through React state would re-render the form, the summaries and the map many times a second.
- **Decision:** `MapController` (a class) owns the MapLibre map; React reads its status through `useSyncExternalStore`. `RoutePlanLayer` draws a plan with 2 sources and 4 layers; selecting a route only changes layer filters, so nothing is sent to MapLibre's worker. The slider's hour is a `HeatmapHour` store, not React state: dragging re-renders only the slider, and the map listens directly. `HeatmapLayer` has its own source and gets its squares once per plan. A new hour swaps one color rule, at most once a frame (`requestAnimationFrame`, latest hour wins). MapLibre's source shows that a data-driven color is never animated and that an unchanged rule is skipped, so no transition is set.
- **Trade-off:** a less familiar pattern than `useState`, and a new color appears one frame later.

### 14. Server data and checks

- **Decision:**
  - Every answer is checked with Zod (`zod/mini`, 18 kB smaller gzipped than full Zod), and the TypeScript types are inferred from the schemas, so the two cannot disagree. A changed field shows a clear error instead of a broken screen.
  - TanStack Query runs the plan as a mutation, so it never runs again by itself. Address search waits 300 ms, caches answers and cancels replaced searches.
  - The browser retries only a network failure, once: the back end already retries providers.
  - The front-end test fixture is made by the back end's real serializer, so the schema test checks the real shape.
- **Trade-off:** the form's limits live in two places; the back end stays the judge.

### 15. Local-clock ETAs

- **Problem:** a trip can cross a time zone line; past it, the origin's clock is an hour off.
- **Decision:** checkpoint ETAs and arrivals show the clock where the truck is, found offline in the browser with `@photostructure/tz-lookup`, so no extra API call is made. Every time shows its zone's name. The departure and the heatmap labels stay in the origin's zone, the one the departure was typed in.
- **Trade-off:** 31 KB more gzipped JavaScript. The lookup is approximate: its README reports about 10% of inhabited points differ from a more exact library, near zone lines. Loading it only when the first plan arrives would remove the size cost from the first page load.

### 16. Few packages

- **Decision:** the runtime packages are React, MapLibre, TanStack Query, Zod and tz-lookup. There is no router, no UI kit and no Testing Library: component tests render to HTML with `react-dom/server`. The slider is a native range input, which gives keyboard, touch and screen reader support for free. MapLibre sits in its own chunk, so the browser keeps it cached when only the app's code changes.
- **Trade-off:** typing and clicking are checked by hand, not by tests.

## Hosting

### 17. Free hosting that wakes up

- **Decision:**
  - The API runs on Render's free plan, described in `render.yaml`. It uses gunicorn with 2 sync workers (one request per process, since httpx documents no thread safety) and a 60 s timeout, and no database.
  - The web app is on Firebase Hosting's CDN with Brotli. Files under `/assets/` are cached for a year, because their names carry a content hash.
  - The free server sleeps after 15 minutes. The page calls `GET /api/health` when it opens and shows "Connecting to the server..." while it retries, for up to 3 minutes.
  - CORS allows only the two Firebase origins, `GET` and `POST`.
  - Production refuses to start without a secret key or CORS origins.
  - The build fails on any `check --deploy` warning.
- **Trade-off:** the first visit after a sleep waits about a minute. The weather cache starts empty after each sleep. Render's outbound IPs are shared, so Open-Meteo's per-IP limits are shared too.

### 18. What was left out

- No login, no saved trips and no database use: the brief does not ask for them. A custom user model (`apps/accounts`) exists only because Django cannot switch to one after the first migration.

## Measured

Locally, with real HERE and Open-Meteo calls: Chicago to Denver, 34,000 lb, December 2026.

| What | Result |
| --- | --- |
| Whole plan, 25-mile checkpoints, no cache | 3.85 s |
| Whole plan, 10-mile checkpoints, no cache | 4.68 s |
| The same 10-mile plan again within the hour (cache) | 2.95 s, no Open-Meteo calls |
| Open-Meteo locations per 10-mile plan | 425 without the cache; 364 on a new corridor; 0 when repeated |
| Plan answer, 10-mile | 167 KB JSON, 34 KB gzipped (heatmap: 16 KB) |
| Heatmap squares built in the browser, once per plan | 1.3 ms (121 cells); 2.4 ms (250, the most allowed) |
| One slider hour's color rule | about 0.001 ms |
| App JavaScript | 385 kB, 128 kB gzipped |
| MapLibre chunk (cached apart) | 1,085 kB, 299 kB gzipped |
| Tests | 274 back end, 187 front end |

Not measured yet: plan time on the hosted server's 0.1 CPU.
