# BRICS AgriN — Demo Runbook

Everything a non-author needs to run a clean demo. Windows + Docker Desktop assumed;
commands run from the repo root unless noted.

## Morning-of checklist (~5 minutes)

1. **Start the stack** (migrations run automatically inside the container):
   ```
   docker compose up --build -d
   ```
   Wait until `docker ps` shows all three containers healthy/started
   (`brics-agrin-api`, `brics-agrin-postgres`, `brics-agrin-qdrant`).

2. **Seed the demo cache** (real upstream fetches → instant responses later; idempotent):
   ```
   .venv\Scripts\python.exe scripts\seed_demo_cache.py          # from repo root venv
   ```
   Success = "All 6 demo point(s) seeded successfully." Needs internet once.
   Weather cache lives ~3 h — re-run if the demo is later in the day. Soil cache ~30 days.

3. **Spot-check** (browser or curl):
   - `http://localhost:8000/healthz` → `{"status":"ok","db":true,"qdrant":true}`
   - `http://localhost:8000/v1/environment?lat=30.5&long=75.5` → fast, `"cached": true`,
     no `"stale"`/`"degraded"` flags.

4. **Dashboard**: `cd web && npm run dev` → http://localhost:3000.

## Demo coordinates (all pre-seeded)

| Point | lat | long |
|---|---|---|
| Mansa, Punjab (IN) | 30.50 | 75.50 |
| Vidisha, MP (IN) | 23.31 | 77.44 |
| Primavera do Leste, MT (BR) | -15.54 | -54.34 |
| Quzhou, Hebei (CN) | 36.76 | 114.95 |
| Stavropol (RU) | 45.43 | 40.20 |
| Hertzogville, Free State (ZA) | -28.09 | 26.08 |

`--list` on the seed script prints grid keys; subset args seed single points.

## Rate-limit demo toggle

Per-process in-memory limiter (60 req/min default). To demo 429 behavior live:
set `RATE_LIMIT_REQUESTS=5` in `.env`, restart only the api container:
```
docker compose up -d --force-recreate api
```
Sixth rapid request → HTTP 429 with structured error. Restore the value afterwards.
(Reset also happens on any restart — that's the documented per-process limitation.)

## Startup config messages (what the log means)

On boot the app logs one of:
- `WARNING ... Public interop routes enabled but PUBLIC_API_KEYS is empty — endpoints will reject every request` → you forgot keys; add to `.env` and recreate the api container.
- INFO confirmation when ≥1 key is provisioned. Note: plain `docker compose up` container logs show WARNING-level reliably; the INFO line may not surface under uvicorn's default log config — absence of the warning means keys loaded.

## Smoke-test template (reuse after any change)

| Group | Check | Expect |
|---|---|---|
| healthz | GET /healthz | ok, db+qdrant true |
| environment | GET seeded coord | cached=true, no stale/degraded |
| diagnose | POST leaf image | diagnostic_id + top3 |
| advisory | POST seeded coord (en) | plan + sources + env context |
| public auth | valid / missing / wrong key | 200 / 401 / 403 |

## Troubleshooting

- **Wiped volumes (`down -v`) or fresh clone:** stack recreates schema automatically at boot;
  then RE-RUN THE SEED SCRIPT (step 2). Advisory still works on an empty Qdrant via its
  built-in fallback guidance chunk — but full RAG citations need re-ingestion
  (`scripts/ingest_fao_docs.py`).
- **Environment calls slow (>4 s):** you hit an unseeded coordinate — expected for live
  upstream fetches; use seeded coords for demos.
- **`stale`/`degraded` flags appear:** upstreams unreachable or expired cache served — check
  internet; this is designed behavior, not a bug.
- **Port conflicts:** host mappings are API 8000, Postgres 5433, Qdrant 6333 — free them or
  adjust `.env`.
- **Full reset:** `docker compose down -v && docker compose up --build -d`, wait healthy,
  re-seed. Total ~3–5 min including image rebuild.
