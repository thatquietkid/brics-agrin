# BRICS AgriN — Video Walkthrough Shot List

Target: **6–8 minutes** total. Record at 1080p; Swagger UI at `http://localhost:8000/docs`,
dashboard at `http://localhost:3000`. Assistant produced deck + script; human records/exports.
**Definition of done:** exported file shared with the team — not "recording in progress".

## Pre-flight (before recording, ~5 min)
1. `docker compose up --build -d` → all healthy.
2. `.venv\Scripts\python.exe scripts\seed_demo_cache.py` → "All 6 demo point(s) seeded".
3. Spot-check `http://localhost:8000/healthz` and one seeded `/v1/environment` call (instant).
4. Close stray tabs; have `plant-disease-test-images/crops-tomato.jpg` ready.

| # | Shot | On screen | Say (script beats) | Time |
|---|---|---|---|---|
| 1 | Intro | Terminal: `healthz` 200 response | "BRICS AgriN — diagnosis, environment, advisories, and public interop for smallholder farmers. Stack is up: DB, vector store, API." | 0:30 |
| 2 | Environment, seeded | Swagger → GET `/v1/environment?lat=30.5&long=75.5` | "A farmer's field in Punjab. Seeded demo cache answers in milliseconds — this is the offline-resilience story." Point at `cached: true`, absent `stale`/`degraded`. | 1:00 |
| 3 | Degradation flag demo | Stop internet adapter OR temporarily block upstreams; repeat call on an unseeded coord | "When upstreams are unreachable we serve clearly-labeled stale or default data — `stale: true`, `degraded: true`. Never silently wrong." Restore connection after. | 1:00 |
| 4 | Diagnose | Swagger → POST `/v1/diagnose` with tomato image | "Leaf photo in, top-3 disease predictions out. Runs on CPU via ONNX — no GPU required." | 0:45 |
| 5 | Advisory multilingual | POST `/v1/advisory` twice: `language=en`, then `hi`; same coords (warm) | "The 7-day action plan is grounded in the farmer's actual soil pH, ET₀ forecast, and FAO guidance chunks — here in English and Hindi." Note warm-repeat speed honestly. | 1:30 |
| 6 | Public interop | GET `/v1/public/soil-models?region=india` with key → then **no key** → **wrong key** | "Government agencies get regional aggregates over a documented API — 200 with a valid key, 401 without, 403 with a bad one." | 1:00 |
| 7 | Dashboard flow | Browser: map → click field → upload photo → advisory panel | "The same capabilities for the farmer: pick the field, snap the leaf, read the plan in their language." | 1:30 |
| 8 | Trade-off close | Slide 5 + honesty slide from `docs/pitch-deck.md` | "Real numbers: inference ≈56 ms, cold advisories ~16 s because generation dominates — warm repeats are instant. Every limitation is written down, not hidden." | 0:45 |

Total ≈ 8:00. If trimming: shorten #3 to one sentence + one response, cut #7 to 60 s.
