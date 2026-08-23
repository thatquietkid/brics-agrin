"""Day 7 benchmark pass against the Days 3/4 performance targets.

Measures (n samples each, median / p95 reported):
  1. /v1/diagnose end-to-end upload -> response latency
  2. Isolated ONNX inference (in-process, model pre-warmed)  [Day 3 target: <50ms]
  3. /v1/environment cache-hit (seeded demo coordinate)
  4. /v1/environment cache-miss (fresh coordinate, live upstreams)
  5. /v1/advisory cold  (RAG retrieval + Groq generation)    [Day 4 target: 2-4s]
  6. /v1/advisory warm  (repeat request served from advisory_records cache)

Usage:
    python scripts/benchmark.py [--base-url http://localhost:8000] [-n 10]

Measure-only by design - no optimization work in scope (plan S7.7).
"""

import argparse
import asyncio
import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent.parent))

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_IMAGE = REPO_ROOT / "plant-disease-test-images" / "crops-tomato.jpg"

SEEDED_LAT, SEEDED_LON = 30.50, 75.50  # Mansa, Punjab - seeded by seed_demo_cache.py
MISS_LAT, MISS_LON = 42.00, -93.50     # Iowa corn belt - unseeded, SoilGrids has data


def _stats(samples: list[float]) -> dict:
    ms = sorted(s * 1000 for s in samples)
    return {
        "n": len(ms),
        "median_ms": round(statistics.median(ms), 1),
        "p95_ms": round(ms[min(len(ms) - 1, int(len(ms) * 0.95))], 1),
        "min_ms": round(ms[0], 1),
        "max_ms": round(ms[-1], 1),
    }


async def measure(name: str, coro_factory, n: int) -> dict:
    samples = []
    errors = 0
    for _ in range(n):
        start = time.perf_counter()
        try:
            await coro_factory()
            samples.append(time.perf_counter() - start)
        except Exception as exc:  # noqa: BLE001 - record and continue
            errors += 1
            print(f"  [{name}] sample failed: {exc}")
    result = _stats(samples) if samples else {"n": 0}
    result["errors"] = errors
    print(f"{name:38s} median={result.get('median_ms', '-'):>8}ms  "
          f"p95={result.get('p95_ms', '-'):>8}ms  n={result['n']} err={errors}")
    return result


async def isolated_inference_once(image_bytes: bytes) -> None:
    from app.services import vision_inference

    tensor = vision_inference.preprocess_image(image_bytes)
    logits = vision_inference.run_inference(tensor)
    vision_inference.postprocess_logits(logits)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("-n", "--samples", type=int, default=10)
    args = parser.parse_args()

    if not SAMPLE_IMAGE.exists():
        print(f"Sample image missing: {SAMPLE_IMAGE}")
        return 2
    image_bytes = SAMPLE_IMAGE.read_bytes()

    results: dict[str, dict] = {}

    async with httpx.AsyncClient(base_url=args.base_url, timeout=120.0) as client:

        async def env_hit():
            r = await client.get(f"/v1/environment?lat={SEEDED_LAT}&long={SEEDED_LON}")
            r.raise_for_status()

        # True cache-miss: a FRESH coordinate per sample, verified to be a
        # genuine live fetch (not served from cache, not degraded/stale).
        # Coordinates spread across the Iowa corn belt where SoilGrids has data.
        miss_state = {"i": 0}

        async def env_miss():
            i = miss_state["i"]
            miss_state["i"] += 1
            r = await client.get(f"/v1/environment?lat={42.0 + i * 0.07}&long={-93.5 - i * 0.07}")
            r.raise_for_status()
            body = r.json()
            if body["soil"]["cached"] or body["weather"]["cached"]:
                raise RuntimeError("unexpected cache hit - coordinate not fresh")
            if body["soil"]["degraded"] or body["weather"]["degraded"]:
                raise RuntimeError("upstream returned no data for this point")

        async def diagnose():
            r = await client.post(
                "/v1/diagnose",
                files={"file": ("leaf.jpg", image_bytes, "image/jpeg")},
            )
            r.raise_for_status()

        async def advisory(lat: float):
            r = await client.post(
                "/v1/advisory",
                json={"lat": lat, "long": 75.50, "language": "en"},
            )
            r.raise_for_status()

        # warm the ONNX session + confirm stack health before timing
        health = await client.get("/healthz")
        print(f"healthz: {health.status_code} {health.json()}")
        await isolated_inference_once(image_bytes)

        print(f"\n=== benchmarks (n={args.samples}) ===")
        results["diagnose_e2e"] = await measure("diagnose end-to-end", diagnose, args.samples)
        results["onnx_isolated"] = await measure(
            "ONNX inference (isolated)", lambda: isolated_inference_once(image_bytes), args.samples
        )
        results["env_cache_hit"] = await measure("environment cache-hit (seeded)", env_hit, args.samples)
        results["env_cache_miss"] = await measure("environment cache-miss (live upstream)", env_miss, args.samples)

        # Advisory cold: fresh coordinate per sample spaced 0.02 deg apart -
        # safely outside the +/-0.005 deg advisory-cache matching window - and
        # in a band unused by other tests.
        cold_lats = iter(20.0 + i * 0.02 for i in range(args.samples))

        async def advisory_cold():
            await advisory(next(cold_lats))

        await advisory(19.99)  # prime the warm coordinate once
        results["advisory_cold"] = await measure("advisory cold (RAG+Groq)", advisory_cold, args.samples)
        results["advisory_warm"] = await measure("advisory warm (DB-cached)", lambda: advisory(19.99), args.samples)

    print("\n=== summary (ms) ===")
    for name, stats in results.items():
        print(f"{name:38s} {stats}")

    targets = {
        "onnx_isolated": "<50ms (Day 3 target)",
        "advisory_cold": "2000-4000ms (Day 4 target)",
    }
    print("\n=== targets ===")
    for key, label in targets.items():
        if results[key].get("median_ms") is not None:
            print(f"{key}: median {results[key]['median_ms']}ms vs {label}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
