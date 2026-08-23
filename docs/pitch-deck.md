# BRICS AgriN — Pitch Deck (source markdown)

Slide-per-section; restyle into final slides if desired. Numbers come from
`docs/benchmarks.md` (measured 2026-08-22 on this branch) — update together.

---

## Slide 1 — Title
**BRICS AgriN** — Offline-resilient crop disease diagnosis & multilingual advisories for smallholder farmers across BRICS agro-regions.
FastAPI + PostGIS · ONNX vision model · RAG over FAO guidance · Next.js dashboard.

## Slide 2 — Problem
- Crop disease identification needs agronomists farmers don't have.
- Advice must respect **local soil, live weather, and the farmer's language** — generic tips fail.
- Rural connectivity is unreliable: an API that dies with the internet is useless in the field.

## Slide 3 — What we built
One API, four capabilities:
1. **Diagnose** — leaf photo → disease class + confidence (38-class model, ONNX CPU).
2. **Environment** — soil (SoilGrids) + 7-day weather (Open-Meteo) fused per coordinate, DB-cached.
3. **Advisory** — retrieval-augmented 7-day action plan from FAO guidance, grounded in the farmer's real field data, in 5 languages (en/hi/pt/zh/es).
4. **Public interop** — DPG-style regional soil aggregates + disease-alert intake for government agencies (API-key secured).

## Slide 4 — Architecture in one line
Next.js dashboard → FastAPI (modular monolith) → Postgres/PostGIS + Qdrant → external SoilGrids/Open-Meteo/Groq, with layered caching and graceful degradation everywhere the network can fail.

## Slide 5 — Measured performance (honest numbers)
| Path | Median | p95 |
|---|---:|---:|
| Diagnose end-to-end | ~55 ms | ~244 ms |
| Environment (seeded demo point) | ~14 ms | ~155 ms |
| Environment (live upstream fetch) | ~4.3 s | ~14 s |
| Advisory warm repeat | ~53 ms | ~57 ms |
| Advisory cold (RAG+Groq) | **~16 s** | ~18 s |

ONNX inference alone ≈56 ms median vs our <50 ms aspiration — close but not met at the median on this hardware.

## Slide 6 — The honesty slide (known trade-offs)
We state these before a judge finds them:
- **No Redis / modular monolith** — deliberate Day 1 scoping; one deployable service, clean seams for later extraction.
- **Region detection is bbox-coarse** — points near borders (e.g. Punjab–Sindh) resolve to one region; documented overlap behavior.
- **Rate limiting is in-memory, per-process** — resets on restart; single-worker deployment assumption.
- **No key-revocation audit trail** — agency keys are static env-config; revocation = redeploy.
- **NDVI was scoped, never built** — cut early, listed here so it isn't implied.
- **Regional aggregates need a warmed cache** — seeded demo coordinates make them instant; a cold region shows `note`, not fabricated data.
- **Degraded ≠ hidden** — when upstreams fail we serve labeled stale data or clearly-marked defaults (`stale: true`, `degraded: true`); we never pass defaults off as measurements.
- **Advisory cold latency (~16 s)** — dominated by LLM generation; warm repeats are instant. Quality-over-latency trade-off, disclosed.

## Slide 7 — Why this is a Digital Public Good
Open code, open data sources (SoilGrids, Open-Meteo, FAO), multilingual by design, privacy-preserving (coordinates only, no PII), and interop routes designed for government consumption from day one.

## Slide 8 — Ask / roadmap
Quantized or distilled model to clear <50 ms inference; Redis-backed rate limiting + key management; streaming advisory responses; NDVI from Sentinel-2 when scoped again.
