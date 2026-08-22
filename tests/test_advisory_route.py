from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import main
from app.deps import get_db
from app.models.advisory import AdvisoryRecord
from app.models.diagnostic import DiagnosticRecord
from app.services import environmental_aggregator, rag_advisory


@pytest.fixture
def mock_db():
    db = MagicMock(spec=Session)
    db.add = MagicMock()
    db.commit = MagicMock()
    db.refresh = MagicMock(side_effect=lambda obj: setattr(obj, "id", str(uuid4())))
    query_mock = MagicMock()
    db.query.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.order_by.return_value = query_mock
    query_mock.first.return_value = None
    return db


@pytest.fixture
def client(mock_db):
    main.app.dependency_overrides[get_db] = lambda: mock_db
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


class TestAdvisoryRoute:
    def test_generate_advisory_success(self, client, mock_db):
        mock_env = {"soil": {"ph": 6.5}, "weather": {"temp": 25}}
        mock_rag = {
            "crop": "tomato",
            "advisory": "1. Prune blighted leaves\n2. Apply copper fungicide.",
            "language": "en",
            "context_payload": {"test": "data"},
            "sources": ["tomato_ipm_guidelines.md"],
        }

        with patch.object(environmental_aggregator, "get_environment", new_callable=AsyncMock) as mock_get_env, \
             patch.object(rag_advisory, "generate_farmer_advisory", new_callable=AsyncMock) as mock_generate:
            
            mock_get_env.return_value = mock_env
            mock_generate.return_value = mock_rag

            resp = client.post(
                "/v1/advisory",
                json={"lat": 12.9716, "long": 77.5946, "crop": "tomato", "language": "en"},
            )

            assert resp.status_code == 200
            body = resp.json()
            assert "advisory_id" in body
            assert body["crop"] == "tomato"
            assert "Prune blighted leaves" in body["advisory"]
            assert body["language"] == "en"
            assert "tomato_ipm_guidelines.md" in body["sources"]

            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()

    def test_generate_advisory_invalid_lat_long(self, client):
        resp = client.post(
            "/v1/advisory",
            json={"lat": 100.0, "long": 77.5946, "language": "en"},
        )
        assert resp.status_code == 422

    def test_generate_advisory_invalid_diagnostic_id(self, client):
        resp = client.post(
            "/v1/advisory",
            json={"lat": 12.9716, "long": 77.5946, "diagnostic_id": "not-a-valid-uuid"},
        )
        assert resp.status_code == 422

    def test_generate_advisory_environment_failure_503(self, client):
        with patch.object(environmental_aggregator, "get_environment", new_callable=AsyncMock) as mock_get_env:
            mock_get_env.side_effect = environmental_aggregator.OpenMeteoError("Weather API down")

            resp = client.post(
                "/v1/advisory",
                json={"lat": 12.9716, "long": 77.5946, "language": "en"},
            )

            assert resp.status_code == 503
            body = resp.json()
            assert body["detail"]["error"] == "environmental_data_unavailable"
