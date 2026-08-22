from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from app.data.regions import BRICS_REGIONS
from app.models.cache import SoilCache


def _seed_soil(db, lat, long, ph, soc, n_ppm, texture, *, expires_in_days=1):
    row = SoilCache(
        lat=lat,
        long=long,
        grid_key=f"seed:{lat}:{long}",
        payload={
            "ph": ph,
            "organic_carbon_percent": soc,
            "nitrogen_ppm": n_ppm,
            "texture": texture,
        },
        expires_at=datetime.now(timezone.utc) + timedelta(days=expires_in_days),
    )
    db.add(row)
    return row


@pytest.fixture()
def india_cache_data(db):
    _seed_soil(db, 28.61, 77.20, 6.5, 0.5, 400.0, "loam")  # New Delhi
    _seed_soil(db, 19.07, 72.87, 7.5, 1.0, 800.0, "loam")  # Mumbai
    _seed_soil(db, 13.08, 80.27, 7.0, 0.75, 600.0, "clay")  # Chennai
    _seed_soil(db, 51.50, -0.12, 8.2, 2.5, 900.0, "silt")  # London (outside)
    db.commit()


class TestAggregateSoilForRegion:
    def test_aggregates_only_rows_inside_region_bbox(self, db, india_cache_data):
        from app.services.public_soil import aggregate_soil_for_region

        result = aggregate_soil_for_region(db, "india")

        assert result["region"] == "india"
        assert result["region_name"] == "India"
        assert result["sample_count"] == 3

        agg = result["aggregates"]
        assert agg["ph"] == {"mean": pytest.approx(7.0), "min": 6.5, "max": 7.5}
        assert agg["organic_carbon_percent"]["mean"] == pytest.approx(0.75)
        assert agg["nitrogen_ppm"] == {
            "mean": pytest.approx(600.0),
            "min": 400.0,
            "max": 800.0,
        }
        assert agg["texture_mode"] == "loam"
        assert result["note"] is None

    def test_excludes_expired_rows(self, db, india_cache_data):
        from app.services.public_soil import aggregate_soil_for_region

        _seed_soil(db, 22.57, 88.36, 9.9, 4.0, 5000.0, "sand", expires_in_days=-1)
        db.commit()

        result = aggregate_soil_for_region(db, "india")

        assert result["sample_count"] == 3
        assert result["aggregates"]["ph"]["max"] == 7.5

    def test_known_region_without_cached_data_returns_zero_count(self, db):
        from app.services.public_soil import aggregate_soil_for_region

        result = aggregate_soil_for_region(db, "south_africa")

        assert result["region"] == "south_africa"
        assert result["region_name"] == "South Africa"
        assert result["sample_count"] == 0
        assert result["aggregates"] is None
        assert "no cached soil data" in result["note"]

    def test_unknown_region_raises_value_error(self, db):
        from app.services.public_soil import aggregate_soil_for_region

        with pytest.raises(ValueError):
            aggregate_soil_for_region(db, "atlantis")
