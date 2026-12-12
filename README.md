# Truck Weather Router

A web app that helps a truck driver choose the safest route based on weather, load weight and travel time.

> Status: Phase 1 of 7. The domain rules (risk scoring and route ranking) are built and tested. The API, map and deployment come in later phases.

## Back end setup

Needs Python 3.14.

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements/dev.txt
```

## Checks

Run from `backend/`:

```bash
ruff check .          # lint
ruff format --check . # formatting
mypy                  # type check of the domain layer
pytest                # tests
```

## Docs

- [Architecture](docs/ARCHITECTURE.md)
- [Walkthrough](docs/WALKTHROUGH.md): what each phase built and why.

The full README (setup, architecture, decisions, assumptions, known limits and data attribution) comes in Phase 7.
