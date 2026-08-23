# BRICS AgriN — Interoperable Digital Agriculture Network (AgriTech Track)

MVP for a 7-day hackathon build: a digital agriculture platform giving small/marginal farmers
localized, AI-generated agro-advisories using satellite data, soil health, weather forecasting, and
a crop disease diagnostic tool. The same data is exposed as an open API so other BRICS agricultural
agencies can consume it (digital public good requirement).

**Status — Day 2:** Day 1 shipped a runnable skeleton (API contract stubs, Dockerized Postgres
(PostGIS) + Qdrant, Alembic migrations, DB-checked `/healthz`). Day 2 replaced the `/v1/environment`
mock with a real, cache-backed environmental aggregator: soil from SoilGrids (REST with a legacy WCS
mapserver fallback), weather from Open-Meteo, both written through a Postgres cache keyed by grid
cell. The FastAPI app now runs as a first-class `api` service in the Docker Compose stack. Days 3-6
continue to build on this skeleton.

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

## Setup & run

```bash
# 1. Environment file
cp .env.example .env          # Windows: copy .env.example .env

# 2. Start the whole stack: API + Postgres + Qdrant (all health-checked)
docker compose up -d

# The API is now available (migrations run automatically on container start):
#   - API docs:      http://localhost:8000/docs
#   - Health check:  http://localhost:8000/healthz
```

For local development instead (no containerized API), run the backing services and the app directly:

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows PowerShell (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"

docker compose up -d postgres qdrant   # only backing services
alembic upgrade head
uvicorn app.main:app --reload          # -> http://localhost:8000/docs
```

> **Troubleshooting — port 5432 already in use:** if the host already runs its own PostgreSQL on
> 5432, the compose Postgres cannot publish there. Set `POSTGRES_PORT=5433` and update
> `DATABASE_URL` to `localhost:5433` in your local `.env` (as done on this dev machine). The
> containerized `api` service talks to `postgres:5432` on the internal compose network and is
> unaffected.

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
| `SOILGRIDS_BASE_URL` | SoilGrids v2.0 REST API base | `https://rest.isric.org/soilgrids/v2.0` |
| `OPEN_METEO_BASE_URL` | Open-Meteo API base | `https://api.open-meteo.com` |
| `WEATHER_CACHE_TTL_HOURS` | Weather cache TTL (hours) | `3` |
| `SOIL_CACHE_TTL_DAYS` | Soil cache TTL (days) | `30` |
| `API_PORT` | Host port for the containerized API | `8000` |

---

## API surface

| Method | Route | Purpose | Behavior (as of Day 6) |
|---|---|---|---|
| POST | `/v1/diagnose` | Upload leaf image, get disease prediction | Hardcoded top-3 mock JSON (Days 3-4) |
| GET | `/v1/environment?lat=&long=` | Soil + weather for coordinates | **Real data** — SoilGrids + Open-Meteo, Postgres-cache-backed (see below) |
| POST | `/v1/advisory` | Generate advisory from merged context | Static placeholder advisory (Days 3-6) |
| GET | `/v1/public/soil-models?region=` | DPG: regional soil health summary | **Real aggregation** from `soil_cache`, region-bounded; `X-API-Key` required |
| POST | `/v1/public/disease-alerts` | DPG: accept alert submission | **Real persistence** to `public_disease_alerts`; validated, rate-limited, `X-API-Key` required |
| GET | `/healthz` | Liveness/readiness | `{status, db, qdrant}`; 503 if DB unreachable |

For the DPG interop routes (`/v1/public/*`), see the integrator guide:
[`docs/dpg-api-guide.md`](docs/dpg-api-guide.md) — auth, samples, and error codes.

### `/v1/environment` — environmental aggregator (Day 2)

- **Soil** (`app/services/environmental_aggregator.py::fetch_soil`): SoilGrids v2.0 REST
  `/properties/query` for `phh2o, soc, nitrogen, clay, sand, silt` at `0-5cm` (mean), normalized to
  `ph`, `organic_carbon_percent`, `nitrogen_ppm`, and a USDA texture class. If the REST API fails
  after one retry, `fetch_soil_wcs` falls back to the legacy WCS mapserver (`maps.isric.org`) —
  a per-property `GetCoverage` of a ~250m pixel, read with `rasterio` (installed via the optional
  `fallback` extra). Both down → `503`.
- **Weather** (`fetch_weather`): Open-Meteo 7-day daily forecast → `temperature_c`, `rainfall_mm`,
  `et0_mm`, `humidity_percent`/`soil_moisture_percent` (null for now), plus a `daily_forecast` list.
- **Cache**: every response is written through `weather_cache` / `soil_cache` keyed by a truncated
  `grid_key` (e.g. `28.60_77.20`) with an `expires_at` TTL. On a hit (not expired, newest row) no
  outbound call is made. Each section carries a `cached: true/false` flag for the frontend.
- **Failures**: upstream errors after retry map to `503` with
  `{"error": "soilgrids_unavailable"}` or `{"error": "open_meteo_unavailable"}` — never a 500.
- Retry policy per upstream: 10s timeout, one retry on 5xx/connection error.

All request/response bodies are Pydantic models, so `/docs` is fully accurate — the Day 5 frontend
and Day 6 DPG docs build against it.

---

## Testing

```bash
pytest
```

Unit tests never touch the network or the DB; DB-backed cache tests run against a dedicated
`agrin_test` database on the compose Postgres and auto-skip if Postgres is unreachable. The suite
mocks outbound HTTP with `respx` (including the SoilGrids WCS fallback) and patches the router's
service layer for route-level tests. `tests/test_healthz.py` checks `/healthz` returns 503 when the
database is unreachable (which works without Docker running).

## Demo & operations

- **Demo runbook** (`docs/demo-runbook.md`) — morning-of checklist, seeded demo coordinates,
  rate-limit demo toggle, troubleshooting.
- **Seed the demo cache** (`scripts/seed_demo_cache.py`) — fetches real soil/weather for six fixed
  coordinates across all five BRICS regions so demos get instant responses; idempotent, fails
  loudly offline. Re-run after any volume wipe.
- **Graceful degradation** — upstream outages serve labeled stale data (`stale: true`) or clearly
  marked defaults (`degraded: true`); never silently fabricated measurements.
- **Benchmarks** (`docs/benchmarks.md`) — measured latencies vs stated targets, with caveats
  (`scripts/benchmark.py` reproduces them against a running stack).
- **Pitch artifacts** (`docs/pitch-deck.md`, `docs/video-shotlist.md`) — deck incl. known
  trade-offs, and an ~8-minute recording script.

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
  services/          # environmental_aggregator (Day 2); vision/advisory/interop placeholders
alembic/             # migrations
storage/             # local leaf-image uploads
tests/               # pytest suite (unit + DB-backed + route)
Dockerfile           # builds the FastAPI `api` service
docker-compose.yml   # api + postgres + qdrant
```
