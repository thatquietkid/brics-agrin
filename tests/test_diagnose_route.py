from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app import main
from app.deps import get_db
from app.models.diagnostic import DiagnosticRecord
from app.services import vision_inference


@pytest.fixture
def mock_db():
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


class TestDiagnoseRoute:
    def test_diagnose_success_with_mocked_service(self, client, mock_db):
        mock_result = {
            "predicted_class": "Tomato___healthy",
            "confidence": 0.95,
            "top3": [
                {"class": "Tomato___healthy", "confidence": 0.95},
                {"class": "Tomato___Early_blight", "confidence": 0.03},
                {"class": "Tomato___Late_blight", "confidence": 0.02},
            ],
        }

        with patch.object(vision_inference, "diagnose_image", new_callable=AsyncMock) as mock_diagnose:
            mock_diagnose.return_value = mock_result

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
            assert body["top3"][0]["class"] == "Tomato___healthy"
            assert body["top3"][0]["confidence"] == 0.95

            # Verify DB was called
            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()
            added_record = mock_db.add.call_args[0][0]
            assert isinstance(added_record, DiagnosticRecord)
            assert added_record.predicted_class == "Tomato___healthy"
            assert added_record.confidence == 0.95

    def test_diagnose_invalid_content_type(self, client):
        resp = client.post(
            "/v1/diagnose",
            files={"file": ("document.pdf", b"fake-pdf", "application/pdf")},
        )

        assert resp.status_code == 422
        body = resp.json()
        # FastAPI returns validation errors in 'detail' field
        assert "detail" in body

    def test_diagnose_oversize_file(self, client):
        large_content = b"x" * (11 * 1024 * 1024)

        resp = client.post(
            "/v1/diagnose",
            files={"file": ("large.jpg", large_content, "image/jpeg")},
        )

        assert resp.status_code == 422
        body = resp.json()
        assert "detail" in body

    def test_diagnose_empty_file(self, client):
        resp = client.post(
            "/v1/diagnose",
            files={"file": ("empty.jpg", b"", "image/jpeg")},
        )

        assert resp.status_code == 422
        body = resp.json()
        assert "detail" in body

    def test_diagnose_inference_error_returns_500(self, client, mock_db):
        with patch.object(vision_inference, "diagnose_image", new_callable=AsyncMock) as mock_diagnose:
            mock_diagnose.side_effect = RuntimeError("Model failed")

            resp = client.post(
                "/v1/diagnose",
                files={"file": ("leaf.jpg", b"fake-image-bytes", "image/jpeg")},
            )

            assert resp.status_code == 500
            body = resp.json()
            assert body["detail"]["error"] == "inference_failed"

            # Verify no DB commit happened
            mock_db.add.assert_not_called()
            mock_db.commit.assert_not_called()