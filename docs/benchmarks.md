# Benchmarks — BRICS AgriN MVP (Day 7)

Measured 2026-08-22 on the Day 7 hardening branch (`day7/hardening-demo-prep`), against a
rebuilt `docker compose` stack (single uvicorn worker, Postgres/PostGIS + Qdrant containers)
on Windows 11 / Docker Desktop / WSL2. Timing is host-side wall-clock via `scripts/benchmark.py`
(httpx, includes the localhost hop), n=10 per measurement, median + p95 reported.

## Results

| Measurement | Median | p95 | Min | Max | Notes |
|---|---:|---:|---:|---:|---|
| `/v1/diagnose` end-to-end (upload→response) | **55.4 ms** | 243.6 ms | 42.3 | 243.6 | ~9 KB JPEG, multipart upload |
| ONNX inference, isolated & pre-warmed | **55.9 ms** | 79.6 ms | 28.1 | 79.6 | CPUExecutionProvider; Day 3 target <50 ms |
| `/v1/environment` cache-hit (seeded coord) | **14.3 ms** | 155.4 ms | 3.3 | 155.4 | seeded demo point; DB roundtrip only |
| `/v1/environment` cache-miss (live upstream) | **4282 ms** | 14447 ms | 3685 | 14447 | fresh coord/sample incl. SoilGrids+Open-Meteo fetches; 1 sample discarded (coordinate collided with a prior run's cache row) |
| `/v1/advisory` cold (RAG retrieval + Groq) | **16 050 ms** | 18172 ms | 6758 | 18172 | fresh coordinate per sample; Day 4 target was 2–4 s |
| `/v1/advisory` warm (repeat request) | **53.2 ms** | 57.2 ms | 8.0 | 57.2 | served from `advisory_records` cache |

## Against the stated targets

- **Day 3 target — inference <50 ms:** *not met at the median* on this hardware (≈56 ms;
  range 28–80 ms). The end-to-end diagnose path still completes in ≈55 ms median because
  preprocessing/postprocessing overlap with I/O. No optimization attempted (measure-only day);
  if pursued later: INT8 quantization or a smaller backbone.
- **Day 4 target — advisory 2–4 s:** *not met cold.* Realistic cold latency is ~7–18 s,
  dominated by Groq `openai/gpt-oss-120b` generation time (free-tier rate/latency profile) plus
  embedding retrieval. The warm repeat path (~53 ms) makes scripted demo flows instant, and
  this asymmetry is disclosed in the pitch deck rather than papered over.

## Demo-relevant reading

- Seeded demo coordinates answer in ~14 ms regardless of upstream availability — this is why
  `scripts/seed_demo_cache.py` runs before every demo (see `docs/demo-runbook.md`).
- Live cache-miss latency (seconds, occasionally >10 s under upstream load) and the possibility of
  upstream outages are exactly what the Day 7 graceful-degradation layers (stale → labeled defaults)
  exist to cover.

## Method notes & caveats

- n=10 per cell; medians quoted because external-API samples are heavy-tailed.
- Cache-miss samples each used a distinct grid cell; one sample was rejected by the script's own
  freshness verification and excluded (n=9).
- Advisory "cold" coordinates were spaced 0.02° apart, safely outside the ±0.005° advisory-cache
  matching window.
- Numbers include container + network overhead from the host; a judge hitting the API over a LAN
  should expect similar magnitudes, not identical figures.
