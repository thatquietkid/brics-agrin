from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.main import app

client = TestClient(app)

SOIL_URL = "/v1/public/soil-models"


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float):
        self.now += seconds


class TestFixedWindowLimiter:
    def test_allows_requests_up_to_cap_then_blocks(self):
        from app.ratelimit import FixedWindowLimiter

        clock = FakeClock()
        limiter = FixedWindowLimiter(cap=3, window_seconds=60.0, clock=clock)

        assert limiter.allow("k1") is True
        assert limiter.allow("k1") is True
        assert limiter.allow("k1") is True
        assert limiter.allow("k1") is False

    def test_keys_have_independent_windows(self):
        from app.ratelimit import FixedWindowLimiter

        clock = FakeClock()
        limiter = FixedWindowLimiter(cap=2, window_seconds=60.0, clock=clock)

        assert limiter.allow("agency_a") is True
        assert limiter.allow("agency_a") is True
        assert limiter.allow("agency_a") is False
        assert limiter.allow("agency_b") is True

    def test_window_reset_allows_again_after_window_passes(self):
        from app.ratelimit import FixedWindowLimiter

        clock = FakeClock()
        limiter = FixedWindowLimiter(cap=2, window_seconds=60.0, clock=clock)

        limiter.allow("k")
        limiter.allow("k")
        assert limiter.allow("k") is False

        clock.advance(61.0)
        assert limiter.allow("k") is True

    def test_retry_after_zero_when_allowed(self):
        from app.ratelimit import FixedWindowLimiter

        clock = FakeClock()
        limiter = FixedWindowLimiter(cap=2, window_seconds=60.0, clock=clock)

        limiter.allow("k")
        assert limiter.retry_after("k") == 0

    def test_retry_after_positive_seconds_when_blocked(self):
        from app.ratelimit import FixedWindowLimiter

        clock = FakeClock()
        limiter = FixedWindowLimiter(cap=1, window_seconds=60.0, clock=clock)

        limiter.allow("k")
        assert limiter.allow("k") is False

        remaining = limiter.retry_after("k")

        assert 0 < remaining <= 60

    def test_cap_zero_disables_limiting(self):
        from app.ratelimit import FixedWindowLimiter

        clock = FakeClock()
        limiter = FixedWindowLimiter(cap=0, window_seconds=60.0, clock=clock)

        for _ in range(50):
            assert limiter.allow("k") is True


class TestRouteLevelRateLimit:
    @pytest.fixture(autouse=True)
    def tight_limit(self, monkeypatch):
        monkeypatch.setattr(settings, "public_api_keys", "test_agency:test_key")
        monkeypatch.setattr(settings, "public_rate_limit_per_minute", 2)
        from app.ratelimit import reset_rate_limiter

        reset_rate_limiter()

    def test_burst_over_cap_returns_429_with_retry_after(self):
        from app.ratelimit import reset_rate_limiter

        reset_rate_limiter()

        headers = {"X-API-Key": "test_key"}
        params = {"region": "brazil"}

        assert client.get(SOIL_URL, params=params, headers=headers).status_code == 200
        assert client.get(SOIL_URL, params=params, headers=headers).status_code == 200
        blocked = client.get(SOIL_URL, params=params, headers=headers)

        assert blocked.status_code == 429
        assert "retry-after" in {k.lower() for k in blocked.headers}

    def test_second_provisioned_key_unaffected_by_first_key_burst(self, monkeypatch):
        from app.ratelimit import reset_rate_limiter

        reset_rate_limiter()

        monkeypatch.setattr(
            settings,
            "public_api_keys",
            "test_agency:test_key,test_agency_2:test_key_2",
        )

        first = {"X-API-Key": "test_key"}
        second = {"X-API-Key": "test_key_2"}
        params = {"region": "brazil"}

        for _ in range(2):
            client.get(SOIL_URL, params=params, headers=first)
        assert client.get(SOIL_URL, params=params, headers=first).status_code == 429
        assert client.get(SOIL_URL, params=params, headers=second).status_code == 200

    def test_disabled_limit_zero_accepts_burst(self, monkeypatch):
        monkeypatch.setattr(settings, "public_rate_limit_per_minute", 0)
        from app.ratelimit import reset_rate_limiter

        reset_rate_limiter()

        headers = {"X-API-Key": "test_key"}
        params = {"region": "brazil"}

        for _ in range(5):
            resp = client.get(SOIL_URL, params=params, headers=headers)
            assert resp.status_code == 200
