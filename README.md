# GPS Fleet Monitor (TrackPulse)

A full-stack GPS telemetry ingestion and real-time alert engine for fleet monitoring.

> **Status:** Phase 1 complete (5/5 Pytest passing on SQLite); Phase 2 (Telemetry Ingestion Engine) in progress.

---

## Tech Stack

- **Backend**: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Pytest, SQLite (PostgreSQL-ready via `DATABASE_URL`)
- **Frontend**: React, TypeScript, Vite, Tailwind CSS, Leaflet, OpenStreetMap

---

## Development Process & AI/Agentic Workflow

This project is built incrementally in verifiable phases rather than single-pass generation:

1. **Phase 1 — Foundation & Persistence**: Project structure, `.gitignore`, `.env.example`, SQLAlchemy 2.0 models, Alembic migrations (SQLite now, PostgreSQL-compatible schema), `/health`, and device registry (`POST/GET /api/v1/devices`).
2. **Phase 2 — Core Telemetry Ingestion Engine**: Unified `POST /api/v1/telemetry` (`1–500` records), independent per-record validation, `(device_id, event_id)` deduplication & conflict detection, out-of-order state preservation, deterministic locking, and history retrieval.
3. **Phase 3 — Alert & Geofence Engine**: Overspeed, stationary duration, lifespan inactivity detection, Haversine circular geofences (`POST/GET /api/v1/geofences`), and filterable alerts (`GET /api/v1/alerts`).
4. **Phase 4 — Fleet Monitoring Dashboard**: React + TypeScript + Vite + Tailwind + Leaflet/OpenStreetMap UI (stats, live map, device details/history, alert filters, geofence manager).
5. **Phase 5 — Final Verification & Polish**: End-to-end verification, demo seed script, and finalized documentation.

### Key Architectural Decisions (So Far)

- **SQLite First, PostgreSQL-Ready**: Using `sqlite:///./gps_fleet.db` for zero-setup local iteration while keeping SQLAlchemy 2.0 `Mapped` types, `UNIQUE (device_id, event_id)` constraints, and Alembic migrations 100% PostgreSQL-compatible.
- **Skipping Docker for Now**: Focusing on fast local iteration (`uvicorn` + `vite`) before containerizing.
