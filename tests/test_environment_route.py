from fastapi.testclient import TestClient
import pytest

from app import main
from app.deps import get_db
from app.services import environmental_aggregator

SOIL_PAYLOAD = {
    "ph": 6.5,
    "organic_carbon_percent": 0.78,
    "nitrogen_ppm": 650.0,
    "texture": "sandy loam",
}
WEATHER_PAYLOAD = {
    "temperature_c": 28.75,
    "humidity_percent": None,
    "rainfall_mm": 12.5,
    "soil_moisture_percent": None,
    "et0_mm": 6.2,
    "daily_forecast": [],
}


@pytest.fixture
def client():
    main.app.dependency_overrides[get_db] = lambda: None
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


@pytest.fixture
def env_payload():
    return {
        "lat": 28.6,
        "long": 77.2,
        "soil": {**SOIL_PAYLOAD, "cached": False, "stale": False, "degraded": False},
        "weather": {**WEATHER_PAYLOAD, "cached": True, "stale": False, "degraded": False},
        "fetched_at": "2026-08-16T12:00:00Z",
    }


def test_environment_returns_new_shape_with_cached_flags(client, monkeypatch, env_payload):
    async def fake_get_environment(db, lat, long):
        return env_payload

    monkeypatch.setattr(environmental_aggregator, "get_environment", fake_get_environment)

    resp = client.get("/v1/environment?lat=28.6&long=77.2")

    assert resp.status_code == 200
    body = resp.json()
    assert body["lat"] == 28.6
    assert body["long"] == 77.2
    assert body["soil"]["cached"] is False
    assert body["weather"]["cached"] is True
    assert body["soil"]["ph"] == 6.5
    assert body["weather"]["et0_mm"] == 6.2


def test_environment_requires_lat_and_long(client):
    resp = client.get("/v1/environment")

    assert resp.status_code == 422


def test_environment_serializes_stale_and_degraded_flags(client, monkeypatch):
    payload = {
        "lat": 28.6,
        "long": 77.2,
        "soil": {**SOIL_PAYLOAD, "cached": True, "stale": True, "degraded": False},
        "weather": {**WEATHER_PAYLOAD, "cached": False, "stale": False, "degraded": True},
        "fetched_at": "2026-08-16T12:00:00Z",
    }

    async def fake_get_environment(db, lat, long):
        return payload

    monkeypatch.setattr(environmental_aggregator, "get_environment", fake_get_environment)

    resp = client.get("/v1/environment?lat=28.6&long=77.2")

    assert resp.status_code == 200
    body = resp.json()
    assert body["soil"]["cached"] is True
    assert body["soil"]["stale"] is True
    assert body["soil"]["degraded"] is False
    assert body["weather"]["cached"] is False
    assert body["weather"]["stale"] is False
    assert body["weather"]["degraded"] is True


def test_environment_maps_soilgrids_error_to_503(client, monkeypatch):
    async def raise_error(db, lat, long):
        raise environmental_aggregator.SoilGridsError("down")

    monkeypatch.setattr(environmental_aggregator, "get_environment", raise_error)

    resp = client.get("/v1/environment?lat=28.6&long=77.2")

    assert resp.status_code == 503
    assert resp.json()["detail"] == {"error": "soilgrids_unavailable"}


def test_environment_maps_open_meteo_error_to_503(client, monkeypatch):
    async def raise_error(db, lat, long):
        raise environmental_aggregator.OpenMeteoError("down")

    monkeypatch.setattr(environmental_aggregator, "get_environment", raise_error)

    resp = client.get("/v1/environment?lat=28.6&long=77.2")

    assert resp.status_code == 503
    assert resp.json()["detail"] == {"error": "open_meteo_unavailable"}
