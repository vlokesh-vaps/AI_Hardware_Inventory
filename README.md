# Hardware Inventory and Health Dashboard

Flask application for Windows hardware inventory, health checks, hardware change detection, live Prometheus monitoring, predictive risk analysis, and optional AI-generated infrastructure insights.

The application ingests Windows health-check TXT reports, normalizes them into JSON, stores historical snapshots, compares hardware changes, and presents results through a web dashboard and REST API.

## Features

- Header-based parsing and normalization of Windows health-check reports.
- Inventory for CPUs, memory, disks, partitions, GPUs, displays, USB, network adapters, BIOS, motherboard, and installed software.
- Historical snapshots and stable-identifier change detection: ADDED, REMOVED, and CHANGED.
- Health states: HEALTHY, WARNING, CRITICAL, and UNKNOWN.
- Storage alerts and RAM/CPU upgrade recommendations.
- Multi-file upload and local/network directory import.
- Prometheus-backed CPU, memory, disk, service, and process monitoring.
- Predictive failure-risk scoring and storage runway projections.
- Optional NVIDIA NIM / Mistral Nemotron insights with local heuristic fallbacks.
- Computer-to-user/location mappings and JSON file persistence.
- Docker and Docker Compose deployment support.

## Architecture

    Report upload
        -> parser/txt_parser.py
        -> parser/normalizer.py
        -> services/health_service.py
        -> parser/change_detector.py
        -> services/inventory_service.py
        -> templates and REST API

| Layer | Responsibility |
| --- | --- |
| app.py | Flask factory, pages, APIs, uploads, and error handling |
| parser/ | TXT extraction, normalization, and comparison |
| services/ | Inventory, health, monitoring, predictive, and AI services |
| models/ | Dataclasses and canonical schemas |
| templates/ and static/ | Jinja pages, CSS, and browser JavaScript |
| data/ | Reports, snapshots, normalized records, mappings, and changes |

## Requirements

- Python 3.10+
- Modern web browser
- Optional Prometheus and a Windows exporter for live monitoring
- Optional NVIDIA NIM API key for remote AI insights

## Local setup

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env
    python main.py

By default, open http://127.0.0.1:5010/aiinv/. The URL prefix is controlled by APP_PREFIX; set it to an empty value to serve at the root path.

For production, set an explicit SECRET_KEY, use FLASK_ENV=production, and keep FLASK_DEBUG=0.

## Docker

Build the image directly:

    docker build -t ai-inv-dashboard .

Run the container directly:

    docker run -d --name aiinv-dashboard -p 5010:5010 --env-file .env -v ${PWD}/data:/app/data -v ${PWD}/uploads:/app/uploads -v ${PWD}/logs:/app/logs ai-inv-dashboard

Or use Docker Compose:

    docker compose up --build -d

The default address is http://127.0.0.1:5010/aiinv/. Compose persists data/, uploads/, and logs/ through mounted volumes.

## Web pages

| Route | Purpose |
| --- | --- |
| / or /dashboard | Fleet KPIs, health summary, changes, alerts, and predictive overview |
| /inventory | Inventory view for monitored assets |
| /computers | Computer list and ownership mappings |
| /pc/<computer_name> | Detailed hardware, health, history, and software |
| /changes | Hardware change audit log |
| /alerts | Storage alerts and upgrade recommendations |
| /upload | Upload reports or import a report directory |
| /monitoring | Live Prometheus monitoring |
| /predictive | Risk scores, timelines, storage runway, and AI insights |
| /reports | Report and export view |
| /settings | Monitoring and AI configuration status |

With the default prefix, prepend /aiinv to each route.

## REST API

The API is under /api or /aiinv/api with the default prefix.

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | /api/assets | List assets and health summaries |
| GET | /api/assets/<computer_name> | Get an asset and snapshot history |
| GET | /api/changes | Query hardware changes |
| GET | /api/alerts | Get storage and upgrade alerts |
| POST | /api/upload | Process TXT reports as multipart form data |
| GET/POST/DELETE | /api/computers/mappings | Manage computer ownership mappings |
| GET | /api/monitoring/targets | Discover Prometheus targets |
| GET | /api/monitoring/<instance>/current | Current instance metrics |
| GET | /api/monitoring/<instance>/history | Historical instance metrics |
| GET | /api/predictive/at-risk | Systems ranked by predicted risk |
| GET | /api/predictive/timeline | Health history and storage runway |
| GET/POST | /api/ai/insights | Read or regenerate fleet insights |
| POST | /api/ai/ask | Ask a fleet-health question |
| POST | /api/ai/chat | Hardware assistant conversation endpoint |
| GET | /api/reports/export | Export report data |

Example upload:

    curl.exe -X POST http://127.0.0.1:5010/aiinv/api/upload -F "files=@C:\healthcheck\PC-001.txt"

Only TXT reports are accepted. The maximum request size is 100 MB.

## Configuration

Copy .env.example to .env. Important variables:

| Variable | Default | Description |
| --- | --- | --- |
| FLASK_ENV | development | Use production for production checks |
| FLASK_DEBUG | 0 | Flask debug mode |
| HOST / PORT | 0.0.0.0 / 5010 | Bind address and port |
| APP_PREFIX | /aiinv | URL prefix |
| SECRET_KEY | Generated locally | Required in production |
| PROMETHEUS_URL | http://172.16.10.38:9090 | Prometheus base URL |
| PROMETHEUS_TIMEOUT | 5 | Prometheus timeout in seconds |
| CPU_WARNING_PERCENT / CPU_CRITICAL_PERCENT | 80 / 95 | Live CPU thresholds |
| MEMORY_WARNING_PERCENT / MEMORY_CRITICAL_PERCENT | 85 / 95 | Live memory thresholds |
| DISK_WARNING_PERCENT / DISK_CRITICAL_PERCENT | 85 / 95 | Live disk thresholds |
| MONITORED_SERVICES | Spooler,LanmanServer,wuauserv,EventLog | Windows services |
| MONITORED_PROCESSES | chrome.exe,sqlservr.exe,postgres.exe | Windows processes |
| NVIDIA_API_KEY | Empty | Optional AI API key |
| NVIDIA_MODEL | mistralai/mistral-nemotron | NVIDIA NIM model |

Inventory thresholds in config.py include storage warning below 15% free, critical below 5% free, RAM recommendations below 16 GB, and CPU recommendations below 4 cores. Risk tiers are moderate at 25, high at 50, and critical at 75.

Never commit .env, API keys, uploaded reports, or generated application data.

## Data and logs

    data/raw/                 Original uploaded TXT reports
    data/snapshots/           Historical snapshots by computer
    data/normalized/          Latest normalized record per computer
    data/changes/             Hardware change records
    data/user_mappings.json   Computer ownership mappings
    uploads/                  Uploaded report staging copies
    logs/                     Rotating application logs

Existing files in data/, uploads/, and logs/ are application state and should be backed up before maintenance.

## Tests

    pytest -q

Useful focused runs:

    pytest -q tests/test_parser.py
    pytest -q tests/test_change_detector.py
    pytest -q tests/test_health.py
    pytest -q tests/test_routes.py
    pytest -q tests/test_prometheus.py tests/test_predictive_routes.py

The suite covers parsing, normalization, change detection, health rules, routes, mappings, Prometheus integration, and predictive/AI fallbacks.

## Project files

    app.py                 Flask routes and application factory
    config.py              Paths, environment, thresholds, and loggers
    main.py                Development-server entry point
    parser/                TXT parser, normalizer, and change detector
    services/              Inventory, health, monitoring, predictive, and AI services
    models/                Dataclasses and schemas
    templates/             Jinja templates
    static/                CSS and browser JavaScript
    tests/                 Pytest suite
    explain/               Architecture and implementation notes
    Dockerfile             Container image definition
    docker-compose.yml     Persistent container deployment

## Security notes

- Use secure_filename() and the extension allowlist for uploads.
- Keep SECRET_KEY and NVIDIA_API_KEY in environment variables.
- Validate monitoring instance names before querying Prometheus.
- Do not expose full reports, credentials, or environment values in logs or API responses.
- Put the application behind an authenticated reverse proxy before exposing it outside a trusted network.
