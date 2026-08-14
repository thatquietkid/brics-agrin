# BRICS AgriN — Interoperable Digital Agriculture Network (AgriTech Track)

MVP for a 7-day hackathon build: a digital agriculture platform giving small/marginal farmers
localized, AI-generated agro-advisories using satellite data, soil health, weather forecasting, and
a crop disease diagnostic tool. The same data is exposed as an open API so other BRICS agricultural
agencies can consume it (digital public good requirement).

**This is Day 1**: a runnable skeleton — repository structure, API contract stubs for all route
groups, Dockerized Postgres (PostGIS) + Qdrant, Alembic migrations, and a DB-checked `/healthz`.
No real business logic yet; later days plug into this skeleton.

---

## Architecture decision: modular monolith, deliberately no Redis

The MVP is **one deployable FastAPI application** with clean internal module boundaries
(`routers/`, `services/`, `models/`, `schemas/`). Service boundaries are logical, not physical:

- **No Redis.** Caching of external API responses (SoilGrids, Open-Meteo) is done via Postgres
  tables (`weather_cache`, `soil_cache`) keyed by a rounded lat/long `grid_key` with an
  `expires_at` timestamp, checked before every outbound call. This is slower than Redis
  (~5–15ms per lookup) but is one fewer moving part to deploy, debug, and demo — fully sufficient
  at hackathon traffic volumes. Trade-off is deliberate and called out, not hidden.
- **No message broker** (RabbitMQ/Kafka). Modules share one process and one connection pool.
- **No microservices** yet. Boundaries are preserved as module boundaries so the app can be
  decomposed into real microservices post-hackathon without a rewrite.
- Uploaded leaf images go to a local `storage/` volume (not S3/MinIO) for the MVP.

```
                     ┌─────────────────────────────────────┐
                     │  Client (Next.js PWA - built Day 5) │
                     └──────────────────┬──────────────────┘
                                        │ HTTPS
                                        ▼
                     ┌─────────────────────────────────────┐
                     │        FastAPI Application           │
                     │  (single process, modular routers)   │
                     ├─────────────────────────────────────┤
                     │  /v1/diagnose     (disease vision)   │
                     │  /v1/environment  (soil + weather)   │
                     │  /v1/advisory     (RAG + LLM)        │
                     │  /v1/public/*     (BRICS DPG routes) │
                     └───────┬───────────────────┬─────────┘
                             │                   │
                             ▼                   ▼
               ┌───────────────────────┐  ┌───────────────────────┐
               │ PostgreSQL + PostGIS   │  │ Qdrant (vector store) │
               │ - weather_cache        │  │ - FAO advisory docs   │
               │ - soil_cache           │  │   (loaded Day 4)      │
               │ - diagnostic_records   │  └───────────────────────┘
               │ - advisory_records     │
               └───────────────────────┘
```

---

## Prerequisites

- Python 3.11+
- Docker Desktop (with the `postgis/postgis:16-3.4` and `qdrant/qdrant` images pullable)

---

## Setup & run locally

```bash
# 1. Environment file
cp .env.example .env          # Windows: copy .env.example .env

# 2. Python environment + dependencies
python -m venv .venv
.venv\Scripts\activate        # Windows PowerShell (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"

# 3. Start backing services (Postgres + Qdrant), both health-checked
docker compose up -d

# 4. Create schema
alembic upgrade head

# 5. Run the app
uvicorn app.main:app --reload
```

Then open:

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/healthz

> **Troubleshooting — port 5432 already in use:** if the host already runs its own PostgreSQL on
> 5432, the compose Postgres cannot publish there. Set `POSTGRES_PORT=5433` and update
> `DATABASE_URL` to `localhost:5433` in your local `.env` (as done on this dev machine).

---

## Environment variables

| Variable | Purpose | Example |
|---|---|---|
| `APP_ENV` | Runtime environment | `development` |
| `STORAGE_DIR` | Directory for uploaded leaf images | `storage` |
| `DATABASE_URL` | SQLAlchemy Postgres connection string | `postgresql+psycopg2://agrin:...@localhost:5432/agrin` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Credentials used by the compose postgres service | `agrin` |
| `QDRANT_URL` | Qdrant REST/HTTP endpoint | `http://localhost:6333` |
| `QDRANT_API_KEY` | Qdrant API key (empty for local) | |
| `PUBLIC_API_KEY` | Placeholder key for `/v1/public/*` (real auth scoping in Day 6) | `dev_dpg_placeholder_key` |

---

## Day 1 API surface (contract stubs — mock responses, no real logic)

| Method | Route | Purpose | Day 1 behavior |
|---|---|---|---|
| POST | `/v1/diagnose` | Upload leaf image, get disease prediction | Hardcoded top-3 mock JSON |
| GET | `/v1/environment?lat=&long=` | Soil + weather for coordinates | Hardcoded mock payload |
| POST | `/v1/advisory` | Generate advisory from merged context | Static placeholder advisory |
| GET | `/v1/public/soil-models?region=` | DPG: regional soil health summary | Mock summary JSON |
| POST | `/v1/public/disease-alerts` | DPG: accept alert submission | Validate + echo back with generated ID |
| GET | `/healthz` | Liveness/readiness | `{status, db, qdrant}`; 503 if DB unreachable |

All request/response bodies are Pydantic models, so `/docs` is fully accurate from Day 1 — Day 5
frontend and Day 6 DPG docs build against it.

---

## Testing

```bash
pytest
```

`tests/test_healthz.py` checks `/healthz` returns 503 when the database is unreachable (which works
without Docker running). Tests asserting `db: true` require Postgres to be up.

---

## Repository layout

```
app/
  main.py            # FastAPI entrypoint + router registration
  config.py          # pydantic-settings, reads .env
  db.py              # SQLAlchemy engine/session, PostGIS
  deps.py            # shared dependencies (db session, placeholder auth)
  routers/           # /v1/diagnose, /v1/environment, /v1/advisory, /v1/public
  models/            # weather_cache, soil_cache, diagnostic_records, advisory_records
  schemas/           # Pydantic request/response contracts
  services/          # placeholder modules for Days 2-6 logic
alembic/             # migrations
storage/             # local leaf-image uploads
tests/
```
