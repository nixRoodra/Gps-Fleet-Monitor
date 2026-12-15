# GPS Fleet Monitor

A full-stack GPS telemetry ingestion and real-time alert engine for fleet monitoring. Built as a modular monolith with **FastAPI**, **Pydantic v2**, **SQLAlchemy 2.0**, **Alembic**, and a **React + TypeScript + Tailwind CSS + Leaflet/OpenStreetMap** dashboard.

Currently configured with **SQLite** (`sqlite:///./gps_fleet.db`) for zero-setup local development, with PostgreSQL-compatible schemas, constraints, and Alembic migrations ready for production cutover via `DATABASE_URL`.

---

## Features

- **Unified Ingestion (`POST /api/v1/telemetry`)**: Single endpoint supporting `1–500` records (`422` outside bounds). Individual invalid records fail independently (`207 Multi-Status` on partial failures, `200 OK` when all are accepted/duplicate).
- **Idempotency & Conflict Detection**: Enforces `UNIQUE (device_id, event_id)`:
  - Same `event_id` + identical normalized payload → `duplicate` (no-op)
  - Same `event_id` + different payload → `conflict` (rejected, original preserved)
- **Out-of-Order & Equal-Timestamp Safety**: Older or equal-timestamp events persist to `telemetry_events` without overwriting newer `devices` state or triggering spurious alerts.
- **Deadlock-Free Concurrency**: Bulk DB lookups and deterministic `ORDER BY device_id ASC FOR UPDATE` locking (plus `BEGIN IMMEDIATE` on SQLite) prevent lost updates and deadlocks.
- **Four Operational Alert Categories** (non-repeating for continuous conditions):
  1. **Overspeed**: `speed > OVERSPEED_THRESHOLD_KMH` (default `80.0` km/h), resolves when `speed <= threshold`.
  2. **Stationary Duration**: `speed <= STATIONARY_SPEED_THRESHOLD_KMH` (default `2.0` km/h) for `>= STATIONARY_DURATION_SECONDS` (default `300` s), resolves on movement.
  3. **Device Inactivity**: FastAPI `lifespan` periodic sweep detects devices silent for `>= INACTIVITY_THRESHOLD_SECONDS` (default `300` s), resolves on newer telemetry.
  4. **Circular Geofences (Haversine)**: Persists `(device_id, geofence_id) -> is_inside`. First observation initializes state without false alerts; transitions emit `geofence_enter` / `geofence_exit`.
- **Fleet Monitoring Dashboard**: Fleet KPI cards, searchable device list & registration, interactive Leaflet/OpenStreetMap view with circular geofences, device telemetry history, filterable alerts, and geofence creation (with map-click coordinate picking).

---

## Quick Start (Local SQLite)

### One-Command Launch (Recommended)

Run a single script from the repository root to set up `.venv`, apply SQLite migrations, install frontend dependencies (if missing), seed demo data on an empty database, and launch both servers:

- **Windows (PowerShell)**:
  ```powershell
  .\start.ps1
  ```
- **macOS / Linux**:
  ```bash
  chmod +x start.sh && ./start.sh
  ```

*(Pass `-NoSeed` / `--no-seed` to skip automatic demo seeding on an empty database.)*

### Manual Setup (Alternative)

#### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[dev]"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 2. Frontend (second terminal)

```powershell
cd frontend
npm install
npm run dev
```

- **Dashboard**: `http://localhost:5173`
- **API / Swagger**: `http://localhost:8000/docs`
- **Healthcheck**: `http://localhost:8000/health`

### 3. Optional: Seed Demo Data (third terminal)

```powershell
backend\.venv\Scripts\python.exe backend\scripts\seed_demo.py
```

### Switching to PostgreSQL Later

Set `DATABASE_URL` in `backend/.env` (see [.env.example](.env.example)) and run `alembic upgrade head`:

```env
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/gps_fleet
```

---

## Testing

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

```powershell
cd frontend
npm run build
```

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Verifies API and database connectivity (`SELECT 1`) |
| `POST` | `/api/v1/devices` | Register a fleet device (`201`, or `409` if duplicate) |
| `GET` | `/api/v1/devices` | List devices and fleet summary stats |
| `POST` | `/api/v1/telemetry` | Ingest `1–500` telemetry records (`200` / `207` / `422`) |
| `GET` | `/api/v1/devices/{device_id}/telemetry` | Paginated & time-filtered telemetry history |
| `POST` | `/api/v1/geofences` | Create a circular geofence |
| `GET` | `/api/v1/geofences` | List circular geofences |
| `GET` | `/api/v1/alerts` | List alerts filtered by `device_id`, `alert_type`, `is_active` |

---

## Process Documentation, Key Decisions & AI Workflow

### 1. Incremental Development Process

The application was built phase-by-phase with verification and conventional commits at each increment:

1. **Phase 1 — Foundation & SQLite Persistence**: Project layout, `.gitignore`, `.env.example`, SQLAlchemy 2.0 models (`Device`, `TelemetryEvent`, `Geofence`, `DeviceGeofenceState`, `Alert`), Alembic `0001_initial_schema`, `/health`, and `/api/v1/devices`. Verified with `alembic upgrade head` and `5 passed` in Pytest.
2. **Phase 2 — Telemetry Ingestion Engine**: Unified `POST /api/v1/telemetry` (`1–500` records), independent per-record validation, `(device_id, event_id)` deduplication & conflict detection, out-of-order rules, deterministic locking, and `GET /api/v1/devices/{device_id}/telemetry`. Verified with `13 passed` in Pytest (including 4-worker `ThreadPoolExecutor` concurrency).
3. **Phase 3 — Alert & Geofence Engine**: Overspeed, stationary duration (`<= 2.0 km/h`), FastAPI `lifespan` inactivity sweep, Haversine geofences, and `GET /api/v1/alerts`. Verified with `21 passed` in Pytest.
4. **Phase 4 — Fleet Monitoring Dashboard**: React 19 + TypeScript + Vite + Tailwind CSS v4 + Leaflet/OpenStreetMap UI. Verified with `tsc --noEmit && vite build` (`4.08s`).
5. **Phase 5 — Final Verification & Documentation**: Added `backend/scripts/seed_demo.py`, finalized `README.md`, and re-verified backend tests and frontend build.

### 2. Key Engineering Decisions

- **SQLite First, PostgreSQL-Ready**: Using `sqlite:///./gps_fleet.db` with `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, and `BEGIN IMMEDIATE` for concurrent writes allows instant local iteration without Docker/PostgreSQL setup, while keeping SQLAlchemy 2.0 types, `UNIQUE (device_id, event_id)`, and `ORDER BY device_id ASC FOR UPDATE` ready for PostgreSQL.
- **Pre-Registered Devices**: Requiring `POST /api/v1/devices` before ingestion prevents typo'd `device_id`s from polluting fleet state; unknown `device_id`s fail per-record validation without blocking valid records in the same batch.
- **Outer `list[dict[str, Any]]` Batch Schema**: Validating each item with `TelemetryRecordIn.model_validate` inside `ingest_telemetry_batch` ensures malformed records never trigger a whole-batch `422`.
- **Alerts Evaluated Only on Newer Events**: Out-of-order and equal-timestamp events persist to `telemetry_events` without mutating `DeviceGeofenceState` or triggering false alerts.
- **FastAPI Lifespan Loop for Inactivity**: Detects silent devices without introducing Celery or Redis, preserving the modular-monolith architecture.
- **Direct `leaflet` Wrapper**: Avoids React 19 peer-dependency conflicts and gives direct control over `L.circle` geofences and map-click coordinate picking.

### 3. AI / Agentic Workflow (GSD Core)

- **SQLite-First Local Loop**: Local development uses SQLite (`gps_fleet.db`) with Alembic migrations and a one-command launcher (`start.ps1` / `start.sh`) for fast iteration before switching `DATABASE_URL` to PostgreSQL.

#### AI / Agentic Workflow (Get Shit Done — GSD Core)

This project was engineered using **GSD Core (Get Shit Done)**—a spec-driven, context-engineered agentic development framework that replaces ad-hoc single-pass prompting with a structured **Discuss → Plan → Execute → Verify → Ship** lifecycle, explicit phase plans, fresh-context execution subagents, and automated verification gates:

- **Initial Scoping & Domain Deep Research**: Before writing any code, AI was used to decide what to build and to research technical blogs and real-world logistics engineering practices—studying how fleet/logistics companies handle intermittent cellular connectivity (offline 100+ record reconnect bursts), `(device_id, event_id)` duplicate/conflict detection, out-of-order late-arriving GPS packets, and GPS drift while stationary.
- **Prompt Engineering Techniques**:
  - **Role & Context Prompting**: Established full project context, data contracts, and architectural boundaries before asking an AI agent to implement any feature.
  - **Constraint-Based Prompting**: Enforced strict engineering guardrails upfront (modular monolith without Kafka/Redis/Celery, `(device_id, event_id)` uniqueness, deterministic row locking, and explicit out-of-scope limits).
  - **Task Decomposition Prompting**: Divided development into manageable, verifiable stages through the **GSD Core** workflow instead of requesting the entire application in a single prompt.
  - **Edge-Case Prompting (Added & Tested)**: Explicitly prompted for and verified failure/corner cases across Pytest (`21 passed`) and live simulation:
    - Batch size bounds (`0` or `> 500` records rejected with `422`) and mixed-batch `207 Multi-Status` isolation (invalid coordinates, negative speed, and unknown `device_id`s do not block valid records).
    - Intra-batch and cross-request `(device_id, event_id)` deduplication vs. payload conflict detection.
    - Out-of-order and equal-timestamp events persisted to history without regressing `devices` current state or firing spurious alerts.
    - Concurrent overlapping batches (`ThreadPoolExecutor` test) with deterministic locking and SQLite `BEGIN IMMEDIATE` serialization.
    - First-observation geofence initialization without false alerts, non-repeating overspeed/stationary/inactivity alerts, and UTC timestamp serialization across SQLite and the browser.
  - **Iterative Refinement**:
    - Consolidated initially considered separate single-record and batch endpoints into one unified `POST /api/v1/telemetry` endpoint supporting `1–500` records.
    - Identified that reliable deduplication requires a stable event identity and introduced `event_id` as additional telemetry metadata enforced by `UNIQUE (device_id, event_id)`.
  - **Human-in-the-Loop Prompting**: User checkpoints steered scope and UX decisions throughout (pre-registered devices, SQLite-first local setup, incremental feature-by-feature commits, one-command launcher, realistic road-corridor simulation, and human-readable alert formatting).
- **Discuss (Requirements & Ambiguity Resolution)**: Behavioral ambiguities were surfaced and locked in upfront (pre-registered devices vs. auto-registration, `<= 2.0 km/h` stationary GPS drift tolerance, evaluating alerts only on forward-advancing timestamps, and `200`/`207` mixed-batch response semantics).
- **Plan (Phased Roadmap & Contracts)**: Work was decomposed into 5 discrete phases with explicit database constraints, transaction boundaries, and acceptance criteria before execution.
- **Verify (Automated Gates & Live Testing)**: Every phase was gated on automated checks (`alembic upgrade head`, `pytest -v` including concurrency tests, and `tsc --noEmit && vite build`), followed by live end-to-end verification with the road-corridor GPS simulator (`seed_demo.py`).
- **Human-in-the-Loop Oversight & Defect Catching**: Architectural reviews and user testing caught and resolved real edge cases incrementally—including boundary operator precision (`<=` for stationary speed), human-readable alert detail formatting , and UTC timezone serialization across SQLite and the browser.
