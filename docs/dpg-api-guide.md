# BRICS AgriN — DPG Public API Guide

Integrator guide for the `/v1/public/*` interoperability routes (Day 6).
These endpoints are for **server-to-server** callers (Python, cURL, national
data platforms). Browser-based cross-origin JavaScript is not a supported
caller type.

Interactive docs: `http://localhost:8000/docs` (look for the padlock icon on
the *public-dpg* routes).

---

## 1. Authentication

All `/v1/public/*` requests require an API key header:

```
X-API-Key: <your provisioned secret>
```

Keys are provisioned by the AgriN operator as `agency_label:secret` pairs in
the server's `PUBLIC_API_KEYS` environment variable:

```
PUBLIC_API_KEYS=india_agri_ministry:key_aaa...,brazil_embrapa:key_bbb...
```

- The **label** identifies your agency and is recorded as the submitting
  agency (`submitted_by`) on every disease alert you file.
- All provisioned keys currently have identical access (flat model).
- Missing header → `401`; unrecognized key → `403`.
- Rate limit: per-key fixed window of `PUBLIC_RATE_LIMIT_PER_MINUTE`
  requests/minute (default 60). Exceeding it returns `429` with a
  `Retry-After` header.

## 2. GET /v1/public/soil-models

Regional soil-health summary aggregated from the platform's cached SoilGrids
point observations.

| Param   | Type   | Notes |
|---------|--------|-------|
| `region`| string | One of `brazil`, `china`, `india`, `russia`, `south_africa` (case-insensitive) |

Response fields:

- `region`, `region_name`, `generated_at`
- `sample_count` — number of cached soil points inside the region bounding box
- `aggregates` — mean/min/max of `ph`, `organic_carbon_percent`,
  `nitrogen_ppm`, plus modal `texture_mode` (null when no data yet)
- `note` — explains empty aggregates

> **Data availability:** summaries only include points previously fetched via
> `GET /v1/environment`. Warm a region by fetching a few coordinates there
> first (see §4).

```bash
curl -H "X-API-Key: $AGRI_N_KEY" \
     "http://localhost:8000/v1/public/soil-models?region=india"
```

```python
import requests

resp = requests.get(
    "http://localhost:8000/v1/public/soil-models",
    params={"region": "india"},
    headers={"X-API-Key": AGRI_N_KEY},
    timeout=10,
)
resp.raise_for_status()
print(resp.json())
```

## 3. POST /v1/public/disease-alerts

Submit a localized crop-disease outbreak alert. Returns `201` with a
confirmation UUID.

Request body:

| Field         | Type | Required | Constraints |
|---------------|------|----------|-------------|
| `crop`        | str  | yes      | 1–64 chars |
| `disease`     | str  | yes      | 1–128 chars |
| `location`    | obj  | yes      | `lat` ∈ [-90,90], `long` ∈ [-180,180] |
| `severity`    | str  | yes      | one of `low`, `medium`, `high`, `critical` |
| `notes`       | str  | no       | ≤1000 chars |
| `image_url`   | url  | no       | must be http(s); reference only, not uploaded |
| `reported_at` | ISO datetime | no | when the observation was made |

Crop/disease are soft-matched against the platform's known taxonomy
(38 PlantVillage classes). Out-of-taxonomy reports are accepted and stored
with `matches_known_taxonomy = false` — they are never rejected for being
outside the taxonomy.

```bash
curl -X POST "http://localhost:8000/v1/public/disease-alerts" \
     -H "X-API-Key: $AGRI_N_KEY" \
     -H "Content-Type: application/json" \
     -d '{
           "crop": "tomato",
           "disease": "late blight",
           "location": {"lat": 19.076, "long": 72.8777},
           "severity": "high",
           "notes": "Outbreak observed across two fields.",
           "reported_at": "2026-08-22T09:30:00Z"
         }'
```

```python
import requests

resp = requests.post(
    "http://localhost:8000/v1/public/disease-alerts",
    headers={"X-API-Key": AGRI_N_KEY},
    json={
        "crop": "tomato",
        "disease": "late blight",
        "location": {"lat": 19.076, "long": 72.8777},
        "severity": "high",
        "notes": "Outbreak observed across two fields.",
        "reported_at": "2026-08-22T09:30:00Z",
    },
    timeout=10,
)
resp.raise_for_status()
confirmation = resp.json()  # {"id": "<uuid>", "status": "received", ...}
```

## 4. Warming regional aggregates (demo flow)

```bash
for point in "28.61 77.20" "19.07 72.87" "13.08 80.27"; do
  set -- $point
  curl -s "http://localhost:8000/v1/environment?lat=$1&long=$2" > /dev/null
done
# soil-models?region=india now includes these three samples
```

## 5. Error codes

| Status | Meaning |
|--------|---------|
| `401` | Missing `X-API-Key` header |
| `403` | Key not recognized |
| `422` | Validation failure (bad region, field constraints) — detail lists problems |
| `429` | Per-key rate limit exceeded; retry after `Retry-After` seconds |

## 6. Operator notes

- Rotate/revoke keys by editing `PUBLIC_API_KEYS` and restarting the API
  container; there is no runtime revocation API at MVP scope.
- Regional definitions are coarse demo bounding boxes for the five BRICS
  countries; they overlap neighboring geographies.
- Alerts are persisted in `public_disease_alerts` (Alembic revision `0002`).
