import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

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


@pytest.fixture
def db_client(db):
    """Client wired to a real Postgres session (skipped if DB unreachable)."""
    main.app.dependency_overrides[get_db] = lambda: db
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

    def test_generate_advisory_completes_with_degraded_environment(self, client, mock_db):
        """Day 7 graceful degradation: an unreachable-environment scenario now
        yields labeled fallback data instead of raising, so the advisory flow
        must complete normally on that payload."""
        mock_env = {
            "lat": 12.9716,
            "long": 77.5946,
            "grid_key": "12.97_77.59",
            "soil": {"ph": 6.5, "texture": "sandy loam", "cached": False, "stale": False, "degraded": True},
            "weather": {
                "temperature_c": 25.0,
                "rainfall_mm": 0.0,
                "et0_mm": 4.0,
                "daily_forecast": [],
                "cached": False,
                "stale": False,
                "degraded": True,
            },
            "fetched_at": "2026-08-22T00:00:00Z",
        }
        mock_rag = {
            "crop": "general",
            "advisory": "Monitor fields closely.",
            "language": "en",
            "context_payload": {},
            "sources": [],
        }

        with patch.object(environmental_aggregator, "get_environment", new_callable=AsyncMock) as mock_get_env, \
             patch.object(rag_advisory, "generate_farmer_advisory", new_callable=AsyncMock) as mock_generate:

            mock_get_env.return_value = mock_env
            mock_generate.return_value = mock_rag

            resp = client.post(
                "/v1/advisory",
                json={"lat": 12.9716, "long": 77.5946, "language": "en"},
            )

            assert resp.status_code == 200
            assert "Monitor fields" in resp.json()["advisory"]


def _assert_no_decimals(obj):
    assert not isinstance(obj, Decimal)
    if isinstance(obj, dict):
        for v in obj.values():
            _assert_no_decimals(v)
    elif isinstance(obj, list):
        for v in obj:
            _assert_no_decimals(v)


class TestAdvisoryDiagnosticChainRegression:
    """Regression: Decimal confidence from diagnostic_records (Numeric column) must
    never reach the JSONB context_payload — it crashes psycopg2 serialization with
    'Object of type Decimal is not JSON serializable' -> HTTP 500."""

    def test_diagnostic_chain_payload_is_json_safe(self, client, mock_db):
        diag_id = uuid4()
        diag_record = SimpleNamespace(
            id=diag_id,
            predicted_class="Squash___Powdery_mildew",
            confidence=Decimal("0.9876"),
            top3=[{"class": "Squash___Powdery_mildew", "confidence": 0.9876}],
        )
        # 1st .first() -> diagnostic lookup; 2nd .first() -> advisory cache miss
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.side_effect = [
            diag_record,
            None,
        ]

        # Patch below generate_farmer_advisory so the real RAG pipeline
        # (incl. build_context_payload) runs against the Decimal confidence.
        fao_chunks = [{"source_doc": "fao_general.md", "title": "FAO", "header": "h", "content": "c", "score": 0.9}]
        with patch.object(environmental_aggregator, "get_environment", new_callable=AsyncMock) as mock_get_env, \
             patch.object(rag_advisory, "retrieve_fao_context", return_value=fao_chunks) as mock_retrieve, \
             patch.object(rag_advisory, "call_groq_llm", new_callable=AsyncMock) as mock_llm:
            mock_get_env.return_value = {"soil": {"ph": 6.5}, "weather": {"temp": 25}}
            mock_llm.return_value = "1. Apply sulfur spray."

            resp = client.post(
                "/v1/advisory",
                json={
                    "lat": 28.45488,
                    "long": 77.253889,
                    "diagnostic_id": str(diag_id),
                    "crop": "squash",
                    "language": "en",
                },
            )

        assert resp.status_code == 200
        record = mock_db.add.call_args[0][0]
        assert isinstance(record, AdvisoryRecord)
        assert str(record.diagnostic_id) == str(diag_id)
        assert record.context_payload["diagnostic"]["predicted_class"] == "Squash___Powdery_mildew"
        _assert_no_decimals(record.context_payload)

    def test_diagnostic_chain_persists_to_real_jsonb(self, db_client, db):
        diag_id = uuid4()
        db.add(DiagnosticRecord(
            id=diag_id,
            image_path="storage/regression.jpg",
            predicted_class="Squash___Powdery_mildew",
            confidence=Decimal("0.9876"),
            top3=[{"class": "Squash___Powdery_mildew", "confidence": 0.9876}],
        ))
        db.commit()

        # Real generate_farmer_advisory runs; only retrieval + LLM are stubbed,
        # so the JSONB INSERT exercises genuine psycopg2 serialization.
        fao_chunks = [{"source_doc": "fao_general.md", "title": "FAO", "header": "h", "content": "c", "score": 0.9}]
        with patch.object(environmental_aggregator, "get_environment", new_callable=AsyncMock) as mock_get_env, \
             patch.object(rag_advisory, "retrieve_fao_context", return_value=fao_chunks), \
             patch.object(rag_advisory, "call_groq_llm", new_callable=AsyncMock) as mock_llm:
            mock_get_env.return_value = {"soil": {"ph": 6.5}, "weather": {"temp": 25}}
            mock_llm.return_value = "1. Apply sulfur spray.\n2. Improve airflow."

            resp = db_client.post(
                "/v1/advisory",
                json={
                    "lat": 28.45488,
                    "long": 77.253889,
                    "diagnostic_id": str(diag_id),
                    "crop": "squash",
                    "language": "en",
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["crop"] == "squash"

        row = db.query(AdvisoryRecord).filter(AdvisoryRecord.diagnostic_id == UUID(str(diag_id))).first()
        assert row is not None
        json.dumps(row.context_payload)  # must be JSON-serializable
        assert row.context_payload["diagnostic"]["confidence"] == pytest.approx(0.9876)

    def test_persistence_failure_returns_structured_500(self, client, mock_db):
        diag_id = uuid4()
        diag_record = SimpleNamespace(
            id=diag_id,
            predicted_class="Squash___Powdery_mildew",
            confidence=Decimal("0.9876"),
            top3=[],
        )
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.side_effect = [
            diag_record,
            None,
        ]
        mock_db.commit.side_effect = RuntimeError("db write failed")

        with patch.object(environmental_aggregator, "get_environment", new_callable=AsyncMock) as mock_get_env, \
             patch.object(rag_advisory, "generate_farmer_advisory", new_callable=AsyncMock) as mock_generate:
            mock_get_env.return_value = {"soil": {}, "weather": {}}
            mock_generate.return_value = {
                "crop": "squash",
                "advisory": "text",
                "language": "en",
                "context_payload": {},
                "sources": [],
            }

            resp = client.post(
                "/v1/advisory",
                json={"lat": 28.45488, "long": 77.253889, "diagnostic_id": str(diag_id), "language": "en"},
            )

        assert resp.status_code == 500
        assert resp.json()["detail"]["error"] == "advisory_persistence_failed"
