# Truck Weather Router

A web app that helps a truck driver choose the safest route based on weather, load weight and travel time. The front end uses React and MapLibre, and the back end uses Django REST Framework. Routes come from HERE and weather from Open-Meteo.

- **Web app:** https://truck-driver-1f209.web.app
- **API:** https://truck-weather-router-api-b4u8.onrender.com (health check: `/api/health`)

The free API server sleeps after 15 minutes without requests. The first visit after that waits about a minute while it starts; the page says "Connecting to the server..." meanwhile.

> **DESIGN: placeholder only.** The screens use plain layout styles; the final visual design is not applied yet.

## What it does

The driver enters an origin, a destination, a departure time and a load weight, and picks how far apart the checkpoints are: 10, 25 or 50 miles.

| The brief asks for | How the app does it |
| --- | --- |
| 3 route options from a routing API | HERE truck routing gives the main route and up to 2 alternatives. When HERE gives fewer, the app tries a detour on each side and keeps the ones that are real options ([Three routes](#three-routes)) |
| Weather every 10 / 25 / 50 miles, at the truck's arrival time | Checkpoints at mile 0, every interval and the destination. Each gets an ETA from HERE's travel time per road segment, and Open-Meteo's hourly forecast for that time |
| Risk from the risk and load rules | Each checkpoint gets the worst level of wind, rain, snow and the load rules |
| Recommend the best route | Fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time. A sentence says why the route won |
| Routes, checkpoints, risk levels, ETAs and route summaries on a map | Every route on the map. Checkpoint dots are colored by risk; a click opens a popup with the ETA, the risk and its cause, wind, gusts, rain and snow. Beside the map, one card per route: distance, driving time, arrival, average risk, miles per risk level and a checkpoint table |
| A weather heatmap along the trip corridor with a 0–48 hour slider | Square cells within 25 miles of any route, colored by the truck's risk (load included) at each hour, from the departure (hour 0) to 48 hours later |

## How it works

```
Browser (React)                     Django API                          Providers
TripForm  --POST /api/trips/plan--> PlanTripView -> TripPlanner
                                      RouteOptionsFinder -------------> HERE Routing v8
                                      sample_route: checkpoints + ETAs
                                      corridor_grid: heatmap cells
                                      CachedWeatherProvider ----------> Open-Meteo (hourly)
                                      RiskEvaluator -> summarize_route -> RouteRanker
map, route cards, heatmap  <--JSON--  TripPlanSerializer
```

- **Back end layers:** `api -> services -> domain`. The domain (risk rules, sampling, ranking) is pure Python; a test fails the build if it imports Django or anything outside the standard library. HERE and Open-Meteo sit behind interfaces, so tests use fakes and recorded answers, never the network.
- **Front end:** feature folders (`trip-planner`, `route-map`, `heatmap`, `server-status`). The MapLibre map lives in a `MapController` class, not in React state. Moving the slider changes one color rule on one map layer, at most once a frame; only the slider's own label renders again.
- **One plan, few calls:** 1 time zone lookup, 1 to 3 routing calls, and one set of weather calls for every checkpoint and heatmap cell together. A 1-hour weather cache answers repeated plans.

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### API

| Endpoint | Job |
| --- | --- |
| `POST /api/trips/plan` | Routes, checkpoints (ETA, weather, risk), the recommendation and the heatmap |
| `GET /api/geocode?q=` | Up to 5 US places for the address fields, with their time zones |
| `GET /api/health` | `{"status": "ok"}`; the page calls it on open to wake the free server |

Every error has one shape: `{"error": {"code", "message", "field"}}`. Request and answer examples, and every error code: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#plan-request).

## Tech stack

| Part | Tools |
| --- | --- |
| Back end | Python 3.14, Django 5.2, Django REST Framework 3.18, httpx, gunicorn (production) |
| Front end | React 19, TypeScript 6, Vite 8, MapLibre GL 6, TanStack Query 5, Zod 4 |
| Services | HERE (truck routing, address search, the origin's time zone), Open-Meteo (weather), OpenFreeMap (map tiles) |
| Hosting | Render free plan (API), Firebase Hosting Spark plan (web app) |

## Run it locally

You need Python 3.14, Node 22.13 or later, and a HERE API key with Routing v8, Autosuggest and Reverse Geocoding.

**Back end**, from `backend/`:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements/dev.txt
# Copy the back-end lines of .env.example (repo root) to backend/.env, and set HERE_API_KEY.
python manage.py runserver            # http://localhost:8000
```

`runserver` warns about unapplied migrations. No endpoint uses the database, so the warning can be ignored.

**Front end**, from `frontend/`:

```bash
npm install
npm run dev                           # http://localhost:5173
```

The front end calls `http://localhost:8000` by default, so it needs no `.env` locally.

## Checks

From `backend/`:

```bash
ruff check .          # lint
ruff format --check . # formatting
mypy                  # types
pytest                # tests
```

From `frontend/`:

```bash
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
```

GitHub Actions runs the same checks (`.github/workflows/ci.yml`).

## Deploy

- **API (Render):** `render.yaml` is a Render Blueprint. Every push to `main` that changes `backend/` deploys it again. Secrets (`DJANGO_SECRET_KEY`, `HERE_API_KEY`, `CORS_ALLOWED_ORIGINS`) live in Render's dashboard, never in the repo.
- **Web app (Firebase Hosting):** put `VITE_API_BASE_URL=<the API address>` in `frontend/.env.production.local` (gitignored), then from `frontend/`:

```bash
npm run build
firebase deploy --only hosting --project truck-driver-1f209
```

## Decisions and assumptions

The brief leaves some details open. These are the choices made. The reasoning and trade-offs behind them are in [docs/DECISIONS.md](docs/DECISIONS.md).

### Risk rules

- **Shared edges go to the higher level.** Rain at exactly 0.25 in/hr is High, and wind at exactly 35 mph is High. Rain and snow No Travel start just above the edge, because the brief says "> 1.00" and "> 3.0": rain at 1.00 in/hr is Severe.
- **Wind bands have no gaps.** The brief's bands are 25–34 and 35–44, so 34.5 mph is Moderate: everything below 35 mph.
- **Wind means sustained wind**, not gusts. The brief gives one wind number; gusts are shown but not scored.
- **Rain is Open-Meteo's `rain` plus `showers`**, since both are liquid rain. Snow is `snowfall`, in inches of snow per hour.
- **Load rules use the load alone**, and "> 30,000 lb" means more than 30,000. The checkpoint's level is the worst of wind, rain, snow and the load rules.
- **Missing weather is "Unknown"**, never Low: a missing value could hide a worse level. The exception is when the known values already give No Travel.

### Weather at the ETA

- Rain, snow and gusts come from the forecast hour that contains the ETA. Wind comes from the nearest hour mark, because it is a value at one moment.
- Forecasts are cached for 1 hour in cells of 0.1 degree (about 7 miles). A point's weather is the forecast at its cell's center.

### Route summary and ranking

- **Miles per level:** each checkpoint stands for the road halfway to its neighbors, so the miles add up to the route's length.
- **Average risk** is weighted by distance, with Low = 1, Moderate = 2, High = 3 and Severe = 4. The brief gives no numbers; these are our choice. Unknown miles are left out of the average.
- **Ranking**, in order:
  1. Routes with any No Travel checkpoint are left out. If every route has one, no route is recommended, and the app suggests a later departure.
  2. Routes with complete weather data come before routes with Unknown miles.
  3. Then the brief's order: fewest Severe miles, fewest High miles, lowest average risk, shortest time.
- Miles are compared to 0.01 mile, so float noise never decides a winner.

### Three routes

HERE often returns fewer than 3 truck routes (Chicago to Denver gave 2). The app then asks HERE for a route through a point beside the midpoint of the straight line, first on the left, then on the right. The point is 20% of the straight-line distance away. A detour is kept only if it is at most 30% slower than the fastest route and shares at most 80% of its road with a route already found. If 3 routes still cannot be found, the app says why.

### Inputs

- **Departure** is typed as local time at the origin. It must fall between now and 7 days ahead, so the whole trip and the 48-hour heatmap stay inside Open-Meteo's 16-day forecast.
- **Load weight** must be from 1 to 60,000 lb; the upper limit is an assumption. HERE routes the truck on its gross weight: the load plus an assumed 35,000 lb empty truck.
- **US only:** the address search is limited to the United States.

### Times

The departure and the heatmap's hour labels use the origin's time zone. Checkpoint ETAs and route arrivals use the time zone where the truck is, looked up offline in the browser. Every time shows its zone's short name, such as CST or EST.

### Heatmap

Cells cover everything within 25 miles of any route. The app uses the finest of 0.25, 0.5 or 1.0 degree cells that needs at most 250 cells. A longer trip gets no heatmap, and the app says so. Hour 0 is the departure, and each hour is scored with the same risk and load rules as the checkpoints.

## Known limits

- **ETAs follow HERE's driving time.** They include no rest stops or driving-hour breaks.
- **The weather is a forecast**, and its quality drops further ahead.
- **The free server sleeps.** The first request after 15 idle minutes waits about a minute. Each sleep or restart also empties the weather cache, which lives on the server's disk.
- **Open-Meteo's free limits are per IP**, and Render's outbound IPs are shared with other services. The cache keeps this app's calls low.
- **The time zone lookup is approximate** very close to a zone line, so an ETA there can show the neighboring zone's clock.
- **No login and no saved trips.** The brief does not ask for them.

## Data and credits

- Routes, address search and time zones: © HERE
- Weather: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0)
- Map tiles: [OpenFreeMap](https://openfreemap.org/), © OpenMapTiles, © OpenStreetMap contributors
- Time zone lookup in the browser: [@photostructure/tz-lookup](https://github.com/photostructure/tz-lookup) (CC0-1.0)

The map shows the HERE, Open-Meteo and OpenStreetMap credits in its corner.

## Docs

- [Architecture](docs/ARCHITECTURE.md): layers, the API with examples, flows, modules, hosting and tests.
- [Decisions](docs/DECISIONS.md): the main design decisions, their trade-offs, and what was measured.
