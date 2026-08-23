"""Day 7 S7.5: startup config validation.

A stale `.env` (e.g. still carrying the Day-5-era singular PUBLIC_API_KEY)
resolves to zero public keys and every /v1/public/* request 401s silently.
The lifespan hook must log a loud WARNING at boot so a misconfigured demo
environment fails loudly at startup instead of mid-demo.
"""

import logging
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


class TestStartupConfigWarnings:
    def test_zero_public_keys_logs_warning(self, client, caplog):
        caplog.clear()
        with patch("app.main.parse_public_api_keys", return_value={}):
            main._log_startup_config()

        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert any(
            "PUBLIC_API_KEYS" in r.getMessage() and "0" in r.getMessage()
            for r in warnings
        ), f"expected zero-keys warning, got: {[r.getMessage() for r in warnings]}"

    def test_provisioned_keys_log_info_not_warning(self, client, caplog):
        with caplog.at_level(logging.INFO):
            caplog.clear()
            with patch(
                "app.main.parse_public_api_keys",
                return_value={"secret1": "agency_a", "secret2": "agency_b"},
            ):
                main._log_startup_config()

        assert not [r for r in caplog.records if r.levelno == logging.WARNING]
        infos = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
        assert any("2" in msg and "public api key" in msg.lower() for msg in infos), infos

    def test_lifespan_invokes_startup_logging(self, client, caplog, monkeypatch):
        called = []
        monkeypatch.setattr(main, "_log_startup_config", lambda: called.append(True))
        with TestClient(main.app):
            pass
        assert called, "lifespan startup did not invoke _log_startup_config"
