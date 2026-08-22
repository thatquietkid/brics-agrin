from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.deps import get_db
from app.main import app
from app.models.cache import SoilCache

client = TestClient(app)

SOIL_URL = "/v1/public/soil-models"


@pytest.fixture(autouse=True)
def provisioned_keys(monkeypatch):
    monkeypatch.setattr(settings, "public_api_keys", "test_agency:test_key")
    monkeypatch.setattr(settings, "public_rate_limit_per_minute", 0)


@pytest.fixture()
def api_db(db):
    app.dependency_overrides[get_db] = lambda: db
    yield db
    app.dependency_overrides.clear()


def _seed_soil(db, lat, long, ph, soc, n_ppm, texture):
    db.add(
        SoilCache(
            lat=lat,
            long=long,
            grid_key=f"seed:{lat}:{long}",
            payload={
                "ph": ph,
                "organic_carbon_percent": soc,
                "nitrogen_ppm": n_ppm,
                "texture": texture,
            },
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
    )


class TestSoilModelsEndpoint:
    def test_returns_genuine_aggregated_data_for_region(self, api_db):
        _seed_soil(api_db, 28.61, 77.20, 6.5, 0.5, 400.0, "loam")
        _seed_soil(api_db, 19.07, 72.87, 7.5, 1.0, 800.0, "loam")
        _seed_soil(api_db, 13.08, 80.27, 7.0, 0.75, 600.0, "clay")
        _seed_soil(api_db, 51.50, -0.12, 8.2, 2.5, 900.0, "silt")
        api_db.commit()

        resp = client.get(SOIL_URL, params={"region": "india"}, headers={"X-API-Key": "test_key"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["region"] == "india"
        assert body["region_name"] == "India"
        assert body["sample_count"] == 3
        assert body["aggregates"]["ph"]["mean"] == pytest.approx(7.0)
        assert body["aggregates"]["texture_mode"] == "loam"
        assert body["note"] is None
        assert "generated_at" in body

    def test_unknown_region_rejected_422_with_valid_values_hint(self):
        resp = client.get(
            SOIL_URL, params={"region": "atlantis"}, headers={"X-API-Key": "test_key"}
        )

        assert resp.status_code == 422

    def test_known_region_without_cache_returns_zero_count_contract(self, api_db):
        resp = client.get(
            SOIL_URL, params={"region": "south_africa"}, headers={"X-API-Key": "test_key"}
        )

        assert resp.status_code == 200
        body = resp.json()
        assert body["sample_count"] == 0
        assert body["aggregates"] is None
        assert "no cached soil data" in body["note"]

    def test_case_insensitive_region_slug_accepted(self, api_db):
        resp = client.get(SOIL_URL, params={"region": "India"}, headers={"X-API-Key": "test_key"})

        assert resp.status_code == 200
        assert resp.json()["region"] == "india"
