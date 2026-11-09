# AGENTS.md

## Project overview

This repository is a Python Flask application for Windows hardware inventory, health checks, change detection, Prometheus monitoring, predictive risk analysis, and AI-generated infrastructure insights.

The main request flow is:

1. A TXT health-check report is uploaded through the Flask UI or API.
2. `parser/txt_parser.py` extracts report sections.
3. `parser/normalizer.py` converts raw values into the canonical JSON schema.
4. `services/health_service.py` evaluates health and creates upgrade recommendations.
5. `parser/change_detector.py` compares the current report with the previous snapshot.
6. `services/inventory_service.py` persists raw reports, snapshots, normalized records, and change logs under `data/`.
7. `app.py` renders Jinja pages and exposes REST endpoints.

## Repository layout

- `app.py` - Flask application factory, web routes, upload handling, and REST API routes.
- `main.py` - development-server entry point.
- `config.py` - paths, thresholds, environment configuration, and loggers.
- `parser/` - TXT parsing, normalization, and hardware change detection.
- `services/` - inventory persistence, health evaluation, Prometheus integration, predictive analysis, and AI insights.
- `models/schemas.py` - dataclasses and schema definitions.
- `templates/` - Jinja2 HTML pages.
- `static/` - CSS and browser JavaScript.
- `data/` - JSON-based application storage; treat existing data as user-owned.
- `uploads/` - uploaded report staging area.
- `tests/` - pytest unit and integration tests.
- `explain/` - project architecture and implementation notes.

## Development commands

Use the project virtual environment when available:

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Run the application:

```powershell
python main.py
```

Run the test suite:

```powershell
pytest -q
```

## Implementation conventions

- Preserve the existing layered design: routes in `app.py`, parsing in `parser/`, business logic in `services/`, and schemas in `models/`.
- Prefer adding service methods over putting business logic directly in Flask route handlers.
- Keep normalized records JSON-serializable. Convert dataclasses with `to_dict()` or `dataclasses.asdict()` before persistence or template/API output.
- Use stable component identifiers for change detection: serial numbers, device locators, PNP IDs, MAC addresses, or another durable identifier. Do not use list position as an identity.
- Keep health thresholds configurable through `config.py` or environment variables rather than hardcoding them in route code.
- Maintain graceful behavior for incomplete or malformed TXT reports; missing fields should not crash the dashboard.
- Use the existing rotating loggers for parser, application, monitoring, predictive, AI, and error events.
- Preserve backward compatibility for existing JSON files and API response shapes unless the task explicitly requires a breaking change.
- Use `secure_filename()` and extension validation for uploaded files. Do not add support for executable uploads.

## Testing expectations

When changing parser or normalization behavior, update or add tests in `tests/test_parser.py`.

When changing comparison logic, update or add tests in `tests/test_change_detector.py` for `ADDED`, `REMOVED`, `CHANGED`, and identical snapshots.

When changing health rules, update or add tests in `tests/test_health.py` for healthy, warning, critical, and unknown inputs.

When changing routes or APIs, update or add tests in `tests/test_routes.py`, `tests/test_prometheus.py`, or `tests/test_predictive_routes.py` as appropriate.

Run the focused tests first, then run the complete suite with `pytest -q`.

## Data and safety rules

- Do not delete, reset, or rewrite existing `data/`, `uploads/`, or `logs/` content unless the user explicitly requests it.
- Do not commit generated snapshots, uploaded reports, logs, API keys, or other secrets.
- Do not expose full report contents, credentials, or environment values in logs or API responses.
- Use environment variables for secrets. In particular, `NVIDIA_API_KEY` must come from the environment; never add a real key to source code, tests, or documentation.
- Production must provide `SECRET_KEY` explicitly and must leave `FLASK_DEBUG` disabled.
- Treat Prometheus and AI integrations as optional external dependencies. Preserve clear error handling and local heuristic fallbacks when they are unavailable.
- Validate user-controlled route parameters and external monitoring instances before using them in requests.

## Change workflow

Before editing, inspect the relevant tests and nearby implementation. Make the smallest coherent change, preserve unrelated user changes, and use `apply_patch` for file edits.

After editing:

1. Run focused tests for the changed component.
2. Run `pytest -q` when practical.
3. Report changed files, verification performed, and any remaining configuration or environment requirements.

