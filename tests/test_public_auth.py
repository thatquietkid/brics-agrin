from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.main import app

client = TestClient(app)

PROVISIONED_KEYS = "india_agri_ministry:test_key_india,brazil_embrapa:test_key_brazil"
SOIL_URL = "/v1/public/soil-models"
ALERT_URL = "/v1/public/disease-alerts"

ALERT_PAYLOAD = {
    "crop": "tomato",
    "disease": "early blight",
    "location": {"lat": 28.61, "long": 77.20},
    "severity": "high",
}


@pytest.fixture(autouse=True)
def provisioned_keys(monkeypatch):
    monkeypatch.setattr(settings, "public_api_keys", PROVISIONED_KEYS)


class TestParsePublicApiKeys:
    def test_parses_label_secret_pairs_into_lookup_map(self):
        from app.auth import parse_public_api_keys

        parsed = parse_public_api_keys(
            "india_agri_ministry:test_key_india,brazil_embrapa:test_key_brazil"
        )

        assert parsed == {
            "test_key_india": "india_agri_ministry",
            "test_key_brazil": "brazil_embrapa",
        }

    def test_trims_whitespace_and_skips_empty_entries(self):
        from app.auth import parse_public_api_keys

        parsed = parse_public_api_keys("  agency_a : key_a , , agency_b:key_b ")

        assert parsed == {"key_a": "agency_a", "key_b": "agency_b"}

    def test_empty_config_yields_no_keys(self):
        from app.auth import parse_public_api_keys

        assert parse_public_api_keys("") == {}

    def test_malformed_entry_without_separator_is_skipped(self):
        from app.auth import parse_public_api_keys

        parsed = parse_public_api_keys("garbage_no_colon,agency_a:key_a")

        assert parsed == {"key_a": "agency_a"}

    def test_duplicate_secret_keeps_first_label(self):
        from app.auth import parse_public_api_keys

        parsed = parse_public_api_keys("agency_a:dup_key,agency_b:dup_key")

        assert parsed == {"dup_key": "agency_a"}


class TestAuthMatrixSoilModels:
    def test_missing_api_key_rejected_401_with_www_authenticate(self):
        resp = client.get(SOIL_URL, params={"region": "brazil"})

        assert resp.status_code == 401
        assert resp.headers["www-authenticate"] == "ApiKey"

    def test_unknown_api_key_rejected_403(self):
        resp = client.get(
            SOIL_URL, params={"region": "brazil"}, headers={"X-API-Key": "rogue_key"}
        )

        assert resp.status_code == 403

    def test_valid_provisioned_key_accepted(self):
        resp = client.get(
            SOIL_URL, params={"region": "brazil"}, headers={"X-API-Key": "test_key_brazil"}
        )

        assert resp.status_code == 200


class TestAuthMatrixDiseaseAlerts:
    def test_missing_api_key_rejected_401(self):
        resp = client.post(ALERT_URL, json=ALERT_PAYLOAD)

        assert resp.status_code == 401

    def test_unknown_api_key_rejected_403(self):
        resp = client.post(
            ALERT_URL, json=ALERT_PAYLOAD, headers={"X-API-Key": "rogue_key"}
        )

        assert resp.status_code == 403


class TestOpenApiSecurityScheme:
    def test_openapi_declares_api_key_header_scheme(self):
        schema = client.get("/openapi.json").json()

        schemes = schema.get("components", {}).get("securitySchemes", {})
        match = [
            s
            for s in schemes.values()
            if s.get("type") == "apiKey"
            and s.get("in") == "header"
            and s.get("name") == "X-API-Key"
        ]
        assert match, f"expected an X-API-Key apiKey security scheme, got: {schemes}"

    def test_both_public_paths_carry_security_requirement(self):
        schema = client.get("/openapi.json").json()

        for path in (SOIL_URL, ALERT_URL):
            operation = schema["paths"][path]
            secured = [op.get("security") for op in operation.values()]
            assert any(secured), f"{path} has no security requirement: {operation}"
