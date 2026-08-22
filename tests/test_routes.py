from fastapi.testclient import TestClient
import pytest
from unittest.mock import AsyncMock
from sqlalchemy.orm import Session

from app import main
from app.deps import get_db
from app.services import environmental_aggregator, vision_inference


@pytest.fixture
def mock_db():
    from unittest.mock import MagicMock
    db = MagicMock(spec=Session)
    db.add = MagicMock()
    db.commit = MagicMock()
    db.refresh = MagicMock(side_effect=lambda obj: setattr(obj, "id", "12345678-1234-5678-1234-567812345678"))
    return db


@pytest.fixture
def client(mock_db):
    main.app.dependency_overrides[get_db] = lambda: mock_db
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def test_diagnose_returns_top3_mock(client, mock_db, monkeypatch):
    mock_result = {
        "predicted_class": "Tomato_healthy",
        "confidence": 0.95,
        "top3": [
            {"class": "Tomato_healthy", "confidence": 0.95},
            {"class": "Tomato_Early_blight", "confidence": 0.03},
            {"class": "Tomato_Late_blight", "confidence": 0.02},
        ],
    }

    async def fake_diagnose_image(image_bytes):
        return mock_result

    monkeypatch.setattr(vision_inference, "diagnose_image", fake_diagnose_image)

    resp = client.post(
        "/v1/diagnose",
        files={"file": ("leaf.jpg", b"fake-image-bytes", "image/jpeg")},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert "diagnostic_id" in body
    assert body["crop"] == "tomato"
    assert "image_path" in body
    assert len(body["top3"]) == 3
    for item in body["top3"]:
        assert isinstance(item["class"], str)
        assert 0.0 <= item["confidence"] <= 1.0

    # Verify DB was called
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


def test_environment_returns_soil_and_weather(client, monkeypatch):
    async def fake_get_environment(db, lat, long):
        return {
            "lat": lat,
            "long": long,
            "soil": {
                "ph": 6.5,
                "organic_carbon_percent": 0.78,
                "nitrogen_ppm": 650.0,
                "texture": "sandy loam",
                "cached": True,
            },
            "weather": {
                "temperature_c": 28.75,
                "humidity_percent": 64.0,
                "rainfall_mm": 12.5,
                "soil_moisture_percent": 38.0,
                "et0_mm": 6.2,
                "daily_forecast": [],
                "cached": True,
            },
            "fetched_at": "2026-08-16T12:00:00Z",
        }

    monkeypatch.setattr(environmental_aggregator, "get_environment", fake_get_environment)

    resp = client.get("/v1/environment", params={"lat": 28.6, "long": 77.2})

    assert resp.status_code == 200
    body = resp.json()
    assert body["lat"] == 28.6
    assert body["long"] == 77.2
    assert "soil" in body
    assert "weather" in body
    assert body["soil"]["ph"] is not None
    assert body["weather"]["temperature_c"] is not None


def test_environment_rejects_missing_coordinates(client):
    resp = client.get("/v1/environment")

    assert resp.status_code == 422


def test_environment_rejects_out_of_range_latitude(client):
    resp = client.get("/v1/environment", params={"lat": 91.0, "long": 0.0})

    assert resp.status_code == 422


def test_advisory_returns_static_text(client):
    resp = client.post(
        "/v1/advisory",
        json={"lat": 28.6, "long": 77.2, "language": "en", "crop": "wheat"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body["advisory"], str)
    assert len(body["advisory"]) > 0
    assert body["language"] == "en"


def test_soil_models_returns_mock_summary(client):
    resp = client.get("/v1/public/soil-models", params={"region": "punjab"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["region"] == "punjab"
    assert "soil_health" in body


def test_disease_alerts_accepts_and_echoes_with_id(client):
    payload = {
        "crop": "wheat",
        "disease": "yellow rust",
        "location": {"lat": 28.6, "long": 77.2},
        "severity": "high",
        "notes": "observed on north field",
    }

    resp = client.post("/v1/public/disease-alerts", json=payload)

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"]  # generated UUID
    assert body["received"]["crop"] == "wheat"
    assert body["received"]["disease"] == "yellow rust"
    assert body["status"] == "received"


def test_disease_alerts_rejects_invalid_payload(client):
    resp = client.post("/v1/public/disease-alerts", json={"crop": "wheat"})

    assert resp.status_code == 422
