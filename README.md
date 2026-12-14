# Truck Weather Router

A web app that helps a truck driver choose the safest route based on weather, load weight and travel time.

> Status: Phases 1 to 5 of 7 are built; Phase 6 (login) is not built, by the owner's decision. The back end plans 3 truck routes with weather risk, a recommendation and a weather heatmap, and keeps weather forecasts in a 1-hour file cache to stay inside Open-Meteo's free limits; the web app has the trip form, the map with routes, checkpoints and the heatmap with its 0 to 48 hour slider, and the route summaries. Phase 7 (hosting) is live: the API runs on Render's free plan and the web app on Firebase Hosting's free (Spark) plan. Step 7c (checks on the hosted app) and Step 7d (the full README) are next.

## Live app

- Web app: https://truck-driver-1f209.web.app
- API: https://truck-weather-router-api-b4u8.onrender.com (health check: `/api/health`)

The free API server sleeps after 15 minutes without requests. The first visit after that waits about a minute while it starts; the page says "Connecting to the server..." meanwhile.

## Deploy

- **API (Render):** `render.yaml` is a Render Blueprint. Every push to `main` that changes `backend/` deploys it again. Secrets (`DJANGO_SECRET_KEY`, `HERE_API_KEY`, `CORS_ALLOWED_ORIGINS`) live in Render's dashboard, never in the repo.
- **Web app (Firebase Hosting):** put `VITE_API_BASE_URL=<the API address>` in `frontend/.env.production.local` (gitignored), then from `frontend/`:

```bash
npm run build
firebase deploy --only hosting --project truck-driver-1f209
```

## Back end setup

Needs Python 3.14.

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements/dev.txt
```

Weather forecasts are cached for 1 hour in `backend/.cache/weather`. Deleting that folder empties the cache.

## Checks

Run from `backend/`:

```bash
ruff check .          # lint
ruff format --check . # formatting
mypy                  # type check of the domain layer
pytest                # tests
```

## Front end setup

Needs Node 22.13 or later. The back end must be running on `http://localhost:8000`.

```bash
cd frontend
npm install
npm run dev           # http://localhost:5173
```

Checks, from `frontend/`:

```bash
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
```

## Docs

- [Assessment brief](docs/ASSESSMENT.md): the task, and where each requirement is built.
- [Architecture](docs/ARCHITECTURE.md)
- [Walkthrough](docs/WALKTHROUGH.md): what each phase built and why.

The full README (setup, architecture, decisions, assumptions, known limits and data attribution) comes in Phase 7.
