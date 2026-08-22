from collections import Counter
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.data.regions import find_region
from app.models.cache import SoilCache

_SOIL_MEAN_FIELDS = ("ph", "organic_carbon_percent", "nitrogen_ppm")


def _normalize_slug(region_slug: str) -> str:
    return region_slug.strip().lower().replace("-", "_")


def aggregate_soil_for_region(db: Session, region_slug: str) -> dict:
    slug = _normalize_slug(region_slug)
    entry = find_region(slug)
    if entry is None:
        raise ValueError(f"unknown region: {region_slug}")

    now = datetime.now(timezone.utc)
    rows = (
        db.query(SoilCache)
        .filter(
            SoilCache.expires_at > now,
            SoilCache.lat >= entry["min_lat"],
            SoilCache.lat <= entry["max_lat"],
            SoilCache.long >= entry["min_long"],
            SoilCache.long <= entry["max_long"],
        )
        .all()
    )

    if not rows:
        return {
            "region": slug,
            "region_name": entry["name"],
            "sample_count": 0,
            "aggregates": None,
            "note": "no cached soil data for this region yet; aggregates appear "
            "as points are fetched via /v1/environment",
        }

    textures = Counter(
        row.payload.get("texture") for row in rows if row.payload.get("texture")
    )

    return {
        "region": slug,
        "region_name": entry["name"],
        "sample_count": len(rows),
        "aggregates": {
            field: {
                "mean": round(sum(float(r.payload[field]) for r in rows) / len(rows), 4),
                "min": min(float(r.payload[field]) for r in rows),
                "max": max(float(r.payload[field]) for r in rows),
            }
            for field in _SOIL_MEAN_FIELDS
        }
        | {"texture_mode": textures.most_common(1)[0][0]},
        "note": None,
    }
