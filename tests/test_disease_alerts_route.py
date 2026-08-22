from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.deps import get_db
from app.main import app

client = TestClient(app)

ALERT_URL = "/v1/public/disease-alerts"

VALID_PAYLOAD = {
    "crop": "tomato",
    "disease": "early blight",
    "location": {"lat": 28.61, "long": 77.20},
    "severity": "high",
    "notes": "Spotted on 2 hectares of the north field.",
}


@pytest.fixture(autouse=True)
def provisioned(monkeypatch):
    monkeypatch.setattr(settings, "public_api_keys", "test_agency:test_key")
    monkeypatch.setattr(settings, "public_rate_limit_per_minute", 0)


@pytest.fixture()
def api_db(db: Session):
    app.dependency_overrides[get_db] = lambda: db
    yield db
    app.dependency_overrides.clear()


def _alert_count(db: Session) -> int:
    from sqlalchemy import text

    return db.execute(text("SELECT COUNT(*) FROM public_disease_alerts")).scalar_one()


class TestDiseaseAlertSubmission:
    def test_valid_submission_persists_and_returns_confirmation(self, api_db):
        reported_at = datetime.now(timezone.utc) - timedelta(hours=3)
        resp = client.post(
            ALERT_URL,
            json={**VALID_PAYLOAD, "reported_at": reported_at.isoformat()},
            headers={"X-API-Key": "test_key"},
        )

        assert resp.status_code == 201
        body = resp.json()
        assert body["status"] == "received"
        assert UUID(body["id"])  # confirmation id is a real UUID
        assert body["received_at"]

        from app.models.public_alert import PublicDiseaseAlert

        row = api_db.query(PublicDiseaseAlert).one()
        assert str(row.id) == body["id"]
        assert row.crop == "tomato"
        assert row.disease == "early blight"
        assert float(row.lat) == pytest.approx(28.61)
        assert float(row.long) == pytest.approx(77.20)
        assert row.severity == "high"
        assert row.submitted_by == "test_agency"
        assert row.matches_known_taxonomy is True
        assert row.reported_at is not None
        assert row.created_at is not None

    def test_out_of_taxonomy_report_accepted_with_flag_false(self, api_db):
        resp = client.post(
            ALERT_URL,
            json={
                "crop": "wheat",
                "disease": "stem rust",
                "location": {"lat": -15.79, "long": -47.88},
                "severity": "medium",
            },
            headers={"X-API-Key": "test_key"},
        )

        assert resp.status_code == 201
        from app.models.public_alert import PublicDiseaseAlert

        row = api_db.query(PublicDiseaseAlert).one()
        assert row.crop == "wheat"
        assert row.disease == "stem rust"
        assert row.matches_known_taxonomy is False

    def test_validation_failure_persists_nothing(self, api_db):
        resp = client.post(
            ALERT_URL,
            json={**VALID_PAYLOAD, "severity": "catastrophic"},
            headers={"X-API-Key": "test_key"},
        )

        assert resp.status_code == 422
        assert _alert_count(api_db) == 0

    def test_oversized_notes_rejected_and_not_persisted(self, api_db):
        resp = client.post(
            ALERT_URL,
            json={**VALID_PAYLOAD, "notes": "x" * 1001},
            headers={"X-API-Key": "test_key"},
        )

        assert resp.status_code == 422
        assert _alert_count(api_db) == 0
