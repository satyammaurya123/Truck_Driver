# Truck Weather Router

A web app that helps a truck driver choose the safest route based on weather, load weight and travel time.

> Status: Phases 1 to 5 of 7 are built; Phase 6 (login) is not built, by the owner's decision. The back end plans 3 truck routes with weather risk, a recommendation and a weather heatmap, and keeps weather forecasts in a 1-hour file cache to stay inside Open-Meteo's free limits; the web app has the trip form, the map with routes, checkpoints and the heatmap with its 0 to 48 hour slider, and the route summaries. Phase 7 (hosting on Render's free plan) is in progress: the production code is built (`render.yaml`, gunicorn, gzip, a health check); the deploy is next.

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
