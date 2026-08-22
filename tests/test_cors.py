"""P0: CORS preflight and cross-origin header validation tests."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=True)


class TestCORS:
    """Verify CORSMiddleware is configured correctly for Day 5 Next.js client."""

    def test_cors_preflight_environment(self):
        """OPTIONS /v1/environment from localhost:3000 should return 200 with correct CORS headers."""
        resp = client.options(
            "/v1/environment",
            params={"lat": 0, "long": 0},
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"

    def test_cors_preflight_diagnose(self):
        """OPTIONS /v1/diagnose from localhost:3000 should return 200 with correct CORS headers."""
        resp = client.options(
            "/v1/diagnose",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"

    def test_cors_preflight_advisory(self):
        """OPTIONS /v1/advisory from localhost:3000 should return 200 with correct CORS headers."""
        resp = client.options(
            "/v1/advisory",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"

    def test_cors_header_on_get(self):
        """GET /healthz from localhost:3000 should include allow-origin response header."""
        resp = client.get(
            "/healthz",
            headers={"Origin": "http://localhost:3000"},
        )
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"

    def test_cors_disallows_unknown_origin(self):
        """Requests from an unlisted origin should not get the allow-origin header."""
        resp = client.get(
            "/healthz",
            headers={"Origin": "http://evil.example.com"},
        )
        assert resp.headers.get("access-control-allow-origin") is None
