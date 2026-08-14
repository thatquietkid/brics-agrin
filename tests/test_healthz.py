from fastapi.testclient import TestClient
import pytest

from app import main


@pytest.fixture
def client():
    return TestClient(main.app)


def test_healthz_returns_503_when_db_unreachable(client, monkeypatch):
    monkeypatch.setattr(main, "ping", lambda: False)

    resp = client.get("/healthz")

    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["db"] is False


def test_healthz_returns_200_when_db_and_qdrant_up(client, monkeypatch):
    monkeypatch.setattr(main, "ping", lambda: True)
    monkeypatch.setattr(main, "check_qdrant", lambda: True)

    resp = client.get("/healthz")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": True, "qdrant": True}


def test_healthz_reports_qdrant_down_but_keeps_200(client, monkeypatch):
    monkeypatch.setattr(main, "ping", lambda: True)
    monkeypatch.setattr(main, "check_qdrant", lambda: False)

    resp = client.get("/healthz")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db"] is True
    assert body["qdrant"] is False
