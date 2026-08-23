import re
from datetime import datetime, timedelta, timezone

import httpx
import numpy as np
import pytest
import respx

try:  # rasterio is an optional dependency; only the WCS fallback tests need it
    import rasterio  # noqa: F401
    from rasterio.io import MemoryFile

    HAS_RASTERIO = True
except ImportError:
    HAS_RASTERIO = False

from app.config import settings
from app.models.cache import SoilCache, WeatherCache
from app.services.environmental_aggregator import (
    OpenMeteoError,
    SoilGridsError,
    fetch_soil,
    fetch_soil_wcs,
    fetch_weather,
    get_cached_soil,
    get_cached_weather,
    get_environment,
    get_grid_key,
    texture_class_from_fractions,
    upsert_soil_cache,
    upsert_weather_cache,
)


def _make_int16_tiff(value: int) -> bytes:
    if not HAS_RASTERIO:
        pytest.skip("rasterio not installed")
    with MemoryFile() as mf:
        with mf.open(
            driver="GTiff",
            width=1,
            height=1,
            count=1,
            dtype="int16",
            crs="+proj=igh",
            transform=rasterio.transform.from_origin(0, 0, 250, 250),
        ) as dst:
            dst.nodata = -32768
            dst.write(np.array([[value]], dtype="int16"), 1)
        return mf.read()

SOILGRIDS_REST_FIXTURE = {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [-14.0, 14.5]},
    "properties": {
        "layers": [
            {
                "name": "clay",
                "unit_measure": {"d_factor": 10, "mapped_units": "g/kg", "target_units": "%"},
                "depths": [{"label": "0-5cm", "values": {"mean": 193}}],
            },
            {
                "name": "sand",
                "unit_measure": {"d_factor": 10, "mapped_units": "g/kg", "target_units": "%"},
                "depths": [{"label": "0-5cm", "values": {"mean": 608}}],
            },
            {
                "name": "silt",
                "unit_measure": {"d_factor": 10, "mapped_units": "g/kg", "target_units": "%"},
                "depths": [{"label": "0-5cm", "values": {"mean": 199}}],
            },
            {
                "name": "phh2o",
                "unit_measure": {"d_factor": 10, "mapped_units": "pH*10", "target_units": "-"},
                "depths": [{"label": "0-5cm", "values": {"mean": 65}}],
            },
            {
                "name": "nitrogen",
                "unit_measure": {"d_factor": 100, "mapped_units": "cg/kg", "target_units": "g/kg"},
                "depths": [{"label": "0-5cm", "values": {"mean": 65}}],
            },
            {
                "name": "soc",
                "unit_measure": {"d_factor": 10, "mapped_units": "dg/kg", "target_units": "g/kg"},
                "depths": [{"label": "0-5cm", "values": {"mean": 78}}],
            },
        ]
    },
}


SOILGRIDS_ALL_NULL_FIXTURE = {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [-14.0, 14.5]},
    "properties": {
        "layers": [
            {
                "name": name,
                "unit_measure": {"d_factor": 10},
                "depths": [{"label": "0-5cm", "values": {"mean": None}}],
            }
            for name in ("clay", "sand", "silt", "phh2o", "nitrogen", "soc")
        ]
    },
}

SOILGRIDS_PARTIAL_NULL_FIXTURE = {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [-14.0, 14.5]},
    "properties": {
        "layers": [
            {
                "name": "clay",
                "unit_measure": {"d_factor": 10},
                "depths": [{"label": "0-5cm", "values": {"mean": 193}}],
            },
            {
                "name": "sand",
                "unit_measure": {"d_factor": 10},
                "depths": [{"label": "0-5cm", "values": {"mean": 608}}],
            },
            {
                "name": "silt",
                "unit_measure": {"d_factor": 10},
                "depths": [{"label": "0-5cm", "values": {"mean": 199}}],
            },
            # phh2o/nitrogen/soc missing from response entirely
        ]
    },
}


class TestFetchSoil:
    @respx.mock
    async def test_all_null_means_raise_soilgrids_error(self):
        """Day 7 hardening: a 200-with-null-means response is upstream failure,
        not success — otherwise substituted defaults get persisted as if they
        were real measurements and the WCS fallback never triggers."""
        respx.get(
            "https://rest.isric.org/soilgrids/v2.0/properties/query"
        ).mock(return_value=httpx.Response(200, json=SOILGRIDS_ALL_NULL_FIXTURE))

        with pytest.raises(SoilGridsError):
            await fetch_soil(14.5, -14.0)

    @respx.mock
    async def test_partial_null_means_still_normalize_with_defaults(self):
        """Day 2 behavior preserved: per-property gaps fall back to defaults."""
        respx.get(
            "https://rest.isric.org/soilgrids/v2.0/properties/query"
        ).mock(return_value=httpx.Response(200, json=SOILGRIDS_PARTIAL_NULL_FIXTURE))

        payload = await fetch_soil(14.5, -14.0)

        assert payload["ph"] == 6.5
        assert payload["texture"] == "sandy loam"

    @respx.mock
    async def test_returns_normalized_soil_payload(self):
        respx.get(
            "https://rest.isric.org/soilgrids/v2.0/properties/query"
        ).mock(return_value=httpx.Response(200, json=SOILGRIDS_REST_FIXTURE))

        payload = await fetch_soil(14.5, -14.0)

        assert payload == {
            "ph": 6.5,
            "organic_carbon_percent": 0.78,
            "nitrogen_ppm": 650.0,
            "texture": "sandy loam",
        }

    @respx.mock
    async def test_raises_soilgrids_error_on_5xx_after_retry(self):
        respx.get(
            "https://rest.isric.org/soilgrids/v2.0/properties/query"
        ).mock(return_value=httpx.Response(503))

        with pytest.raises(SoilGridsError):
            await fetch_soil(14.5, -14.0)

    @respx.mock
    async def test_raises_soilgrids_error_on_connection_error_after_retry(self):
        respx.get(
            "https://rest.isric.org/soilgrids/v2.0/properties/query"
        ).side_effect = httpx.ConnectError("boom")

        with pytest.raises(SoilGridsError):
            await fetch_soil(14.5, -14.0)


OPEN_METEO_FIXTURE = {
    "latitude": 28.6,
    "longitude": 77.2,
    "daily_units": {
        "time": "iso8601",
        "temperature_2m_max": "°C",
        "temperature_2m_min": "°C",
        "precipitation_sum": "mm",
        "et0_fao_evapotranspiration_sum": "mm",
    },
    "daily": {
        "time": ["2026-08-15", "2026-08-16"],
        "temperature_2m_max": [32.5, 33.5],
        "temperature_2m_min": [24.1, 24.9],
        "precipitation_sum": [0.0, 12.5],
        "et0_fao_evapotranspiration_sum": [3.2, 3.0],
    },
}


class TestFetchWeather:
    @respx.mock
    async def test_returns_normalized_weather_payload(self):
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(200, json=OPEN_METEO_FIXTURE)
        )

        payload = await fetch_weather(28.6, 77.2)

        assert payload == {
            "temperature_c": 28.75,
            "humidity_percent": None,
            "rainfall_mm": 12.5,
            "soil_moisture_percent": None,
            "et0_mm": 6.2,
            "daily_forecast": [
                {
                    "date": "2026-08-15",
                    "temperature_min_c": 24.1,
                    "temperature_max_c": 32.5,
                    "precipitation_mm": 0.0,
                    "et0_mm": 3.2,
                },
                {
                    "date": "2026-08-16",
                    "temperature_min_c": 24.9,
                    "temperature_max_c": 33.5,
                    "precipitation_mm": 12.5,
                    "et0_mm": 3.0,
                },
            ],
        }

    @respx.mock
    async def test_raises_open_meteo_error_on_5xx_after_retry(self):
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(503)
        )

        with pytest.raises(OpenMeteoError):
            await fetch_weather(28.6, 77.2)

    @respx.mock
    async def test_raises_open_meteo_error_on_connection_error_after_retry(self):
        respx.get("https://api.open-meteo.com/v1/forecast").side_effect = httpx.ConnectError(
            "boom"
        )

        with pytest.raises(OpenMeteoError):
            await fetch_weather(28.6, 77.2)


WCS_VALUES = {"phh2o": 65, "soc": 78, "nitrogen": 65, "clay": 193, "sand": 608, "silt": 199}


def _mock_wcs_routes():
    for prop, val in WCS_VALUES.items():
        respx.get(url__regex=re.compile(rf"map=%2Fmap%2F{prop}\.map")).mock(
            return_value=httpx.Response(200, content=_make_int16_tiff(val))
        )


class TestFetchSoilWcs:
    @respx.mock
    async def test_wcs_fallback_returns_normalized_soil_payload(self):
        _mock_wcs_routes()

        payload = await fetch_soil_wcs(14.5, -14.0)

        assert payload == {
            "ph": 6.5,
            "organic_carbon_percent": 0.78,
            "nitrogen_ppm": 650.0,
            "texture": "sandy loam",
        }

    @respx.mock
    async def test_raises_soilgrids_error_when_wcs_returns_5xx(self):
        respx.get(url__regex=r"map=%2Fmap%2Fphh2o\.map").mock(
            return_value=httpx.Response(503)
        )
        for prop in ("soc", "nitrogen", "clay", "sand", "silt"):
            respx.get(url__regex=re.compile(rf"map=%2Fmap%2F{prop}\.map")).mock(
                return_value=httpx.Response(200, content=_make_int16_tiff(WCS_VALUES[prop]))
            )

        with pytest.raises(SoilGridsError):
            await fetch_soil_wcs(14.5, -14.0)


class TestCacheReads:
    def test_get_cached_soil_returns_none_when_missing(self, db):
        assert get_cached_soil(db, "28.60_77.20") is None

    def test_get_cached_soil_returns_non_expired_row(self, db):
        row = SoilCache(
            lat=28.6,
            long=77.2,
            grid_key="28.60_77.20",
            payload={"ph": 6.5},
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        db.add(row)
        db.commit()

        assert get_cached_soil(db, "28.60_77.20") is row

    def test_get_cached_soil_ignores_expired_row(self, db):
        row = SoilCache(
            lat=28.6,
            long=77.2,
            grid_key="28.60_77.20",
            payload={"ph": 6.5},
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        db.add(row)
        db.commit()

        assert get_cached_soil(db, "28.60_77.20") is None

    def test_get_cached_weather_returns_none_when_missing(self, db):
        assert get_cached_weather(db, "28.60_77.20") is None

    def test_get_cached_weather_returns_non_expired_row(self, db):
        row = WeatherCache(
            lat=28.6,
            long=77.2,
            grid_key="28.60_77.20",
            payload={"temperature_c": 28.0},
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        db.add(row)
        db.commit()

        assert get_cached_weather(db, "28.60_77.20") is row

    def test_get_cached_weather_ignores_expired_row(self, db):
        row = WeatherCache(
            lat=28.6,
            long=77.2,
            grid_key="28.60_77.20",
            payload={"temperature_c": 28.0},
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        db.add(row)
        db.commit()

        assert get_cached_weather(db, "28.60_77.20") is None


class TestCacheUpserts:
    def test_upsert_soil_cache_sets_ttl_from_config(self, db):
        before = datetime.now(timezone.utc)
        row = upsert_soil_cache(db, 28.6, 77.2, "28.60_77.20", {"ph": 6.5})
        after = datetime.now(timezone.utc)

        expected = timedelta(days=settings.soil_cache_ttl_days)
        assert before + expected - timedelta(seconds=5) <= row.expires_at <= after + expected

    def test_upsert_soil_cache_replaces_existing_row(self, db):
        upsert_soil_cache(db, 28.6, 77.2, "28.60_77.20", {"ph": 6.5})
        upsert_soil_cache(db, 28.6, 77.2, "28.60_77.20", {"ph": 7.0})

        rows = db.query(SoilCache).filter(SoilCache.grid_key == "28.60_77.20").all()
        assert len(rows) == 1
        assert rows[0].payload["ph"] == 7.0

    def test_upsert_weather_cache_sets_ttl_from_config(self, db):
        before = datetime.now(timezone.utc)
        row = upsert_weather_cache(db, 28.6, 77.2, "28.60_77.20", {"temperature_c": 28.0})
        after = datetime.now(timezone.utc)

        expected = timedelta(hours=settings.weather_cache_ttl_hours)
        assert before + expected - timedelta(seconds=5) <= row.expires_at <= after + expected

    def test_upsert_weather_cache_replaces_existing_row(self, db):
        upsert_weather_cache(db, 28.6, 77.2, "28.60_77.20", {"temperature_c": 28.0})
        upsert_weather_cache(db, 28.6, 77.2, "28.60_77.20", {"temperature_c": 29.5})

        rows = db.query(WeatherCache).filter(WeatherCache.grid_key == "28.60_77.20").all()
        assert len(rows) == 1
        assert rows[0].payload["temperature_c"] == 29.5


class TestGetEnvironment:
    @respx.mock
    async def test_cache_miss_fetches_and_writes_both_sections(self, db):
        respx.get("https://rest.isric.org/soilgrids/v2.0/properties/query").mock(
            return_value=httpx.Response(200, json=SOILGRIDS_REST_FIXTURE)
        )
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(200, json=OPEN_METEO_FIXTURE)
        )

        result = await get_environment(db, 14.5, -14.0)

        assert result["lat"] == 14.5
        assert result["long"] == -14.0
        assert result["grid_key"] == "14.50_-14.00"
        assert result["soil"]["cached"] is False
        assert result["weather"]["cached"] is False
        assert result["soil"]["ph"] == 6.5
        assert result["weather"]["temperature_c"] == 28.75
        assert db.query(SoilCache).filter_by(grid_key="14.50_-14.00").count() == 1
        assert db.query(WeatherCache).filter_by(grid_key="14.50_-14.00").count() == 1

    @respx.mock
    async def test_cache_hit_serves_stored_payload_without_http(self, db):
        grid_key = "14.50_-14.00"
        db.add_all(
            [
                SoilCache(
                    lat=14.5,
                    long=-14.0,
                    grid_key=grid_key,
                    payload={"ph": 6.5},
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
                ),
                WeatherCache(
                    lat=14.5,
                    long=-14.0,
                    grid_key=grid_key,
                    payload={"temperature_c": 28.75},
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
                ),
            ]
        )
        db.commit()

        result = await get_environment(db, 14.5, -14.0)

        assert result["soil"]["cached"] is True
        assert result["weather"]["cached"] is True
        assert result["soil"]["ph"] == 6.5
        assert result["weather"]["temperature_c"] == 28.75
        assert len(respx.calls) == 0

    @respx.mock
    async def test_partial_cache_fetches_only_missing_section(self, db):
        db.add(
            SoilCache(
                lat=14.5,
                long=-14.0,
                grid_key="14.50_-14.00",
                payload={"ph": 6.5},
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        db.commit()
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(200, json=OPEN_METEO_FIXTURE)
        )

        result = await get_environment(db, 14.5, -14.0)

        assert result["soil"]["cached"] is True
        assert result["weather"]["cached"] is False
        assert all("soilgrids" not in call.request.url.host for call in respx.calls)

    @respx.mock
    async def test_soil_rest_failure_falls_back_to_wcs(self, db):
        respx.get("https://rest.isric.org/soilgrids/v2.0/properties/query").mock(
            return_value=httpx.Response(503)
        )
        _mock_wcs_routes()
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(200, json=OPEN_METEO_FIXTURE)
        )

        result = await get_environment(db, 14.5, -14.0)

        assert result["soil"] == {
            "ph": 6.5,
            "organic_carbon_percent": 0.78,
            "nitrogen_ppm": 650.0,
            "texture": "sandy loam",
            "cached": False,
            "stale": False,
            "degraded": False,
        }
        row = db.query(SoilCache).filter_by(grid_key="14.50_-14.00").one()
        assert row.payload["ph"] == 6.5


class TestGracefulDegradation:
    @respx.mock
    async def test_weather_failure_serves_expired_row_labeled_stale(self, db):
        db.add(
            WeatherCache(
                lat=28.6,
                long=77.2,
                grid_key="28.60_77.20",
                payload={"temperature_c": 28.0},
                expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            )
        )
        db.commit()
        respx.get("https://rest.isric.org/soilgrids/v2.0/properties/query").mock(
            return_value=httpx.Response(200, json=SOILGRIDS_REST_FIXTURE)
        )
        respx.get("https://api.open-meteo.com/v1/forecast").side_effect = httpx.ConnectError(
            "boom"
        )

        result = await get_environment(db, 28.6, 77.2)

        assert result["weather"]["temperature_c"] == 28.0
        assert result["weather"]["cached"] is True
        assert result["weather"]["stale"] is True
        assert result["weather"]["degraded"] is False
        assert result["soil"]["cached"] is False
        assert result["soil"]["stale"] is False

    @respx.mock
    async def test_soil_total_failure_serves_expired_row_labeled_stale(self, db):
        db.add(
            SoilCache(
                lat=14.5,
                long=-14.0,
                grid_key="14.50_-14.00",
                payload={"ph": 7.2},
                expires_at=datetime.now(timezone.utc) - timedelta(days=40),
            )
        )
        db.commit()
        respx.get("https://rest.isric.org/soilgrids/v2.0/properties/query").mock(
            return_value=httpx.Response(503)
        )
        respx.get(url__regex=r"map=%2Fmap%2F.+\.map").mock(
            return_value=httpx.Response(503)
        )
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(200, json=OPEN_METEO_FIXTURE)
        )

        result = await get_environment(db, 14.5, -14.0)

        assert result["soil"]["ph"] == 7.2
        assert result["soil"]["cached"] is True
        assert result["soil"]["stale"] is True
        assert result["soil"]["degraded"] is False

    @respx.mock
    async def test_soil_failure_with_no_rows_serves_defaults_degraded_not_persisted(self, db):
        respx.get("https://rest.isric.org/soilgrids/v2.0/properties/query").side_effect = (
            httpx.ConnectError("boom")
        )
        respx.get(url__regex=r"map=%2Fmap%2F.+\.map").mock(
            return_value=httpx.Response(503)
        )
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(200, json=OPEN_METEO_FIXTURE)
        )

        result = await get_environment(db, 14.5, -14.0)

        soil = result["soil"]
        assert set(soil) >= {"ph", "texture", "cached", "stale", "degraded"}
        assert soil["cached"] is False
        assert soil["stale"] is False
        assert soil["degraded"] is True
        assert db.query(SoilCache).filter_by(grid_key="14.50_-14.00").count() == 0

    @respx.mock
    async def test_weather_failure_with_no_rows_serves_defaults_degraded_not_persisted(self, db):
        respx.get("https://rest.isric.org/soilgrids/v2.0/properties/query").mock(
            return_value=httpx.Response(200, json=SOILGRIDS_REST_FIXTURE)
        )
        respx.get("https://api.open-meteo.com/v1/forecast").side_effect = httpx.ConnectError(
            "boom"
        )

        result = await get_environment(db, 14.5, -14.0)

        weather = result["weather"]
        assert weather["degraded"] is True
        assert weather["cached"] is False
        assert weather["stale"] is False
        assert isinstance(weather["daily_forecast"], list)
        assert db.query(WeatherCache).filter_by(grid_key="14.50_-14.00").count() == 0

    @respx.mock
    async def test_live_fetch_wins_over_expired_rows_and_repairs_cache(self, db):
        db.add_all(
            [
                SoilCache(
                    lat=14.5,
                    long=-14.0,
                    grid_key="14.50_-14.00",
                    payload={"ph": 9.9},
                    expires_at=datetime.now(timezone.utc) - timedelta(days=1),
                ),
                WeatherCache(
                    lat=14.5,
                    long=-14.0,
                    grid_key="14.50_-14.00",
                    payload={"temperature_c": 99.0},
                    expires_at=datetime.now(timezone.utc) - timedelta(hours=6),
                ),
            ]
        )
        db.commit()
        respx.get("https://rest.isric.org/soilgrids/v2.0/properties/query").mock(
            return_value=httpx.Response(200, json=SOILGRIDS_REST_FIXTURE)
        )
        respx.get("https://api.open-meteo.com/v1/forecast").mock(
            return_value=httpx.Response(200, json=OPEN_METEO_FIXTURE)
        )

        result = await get_environment(db, 14.5, -14.0)

        assert result["soil"]["ph"] == 6.5
        assert result["soil"]["stale"] is False
        assert result["weather"]["temperature_c"] == 28.75
        assert result["weather"]["stale"] is False


class TestGetGridKey:
    def test_truncates_lat_and_long_to_two_decimals(self):
        assert get_grid_key(28.605, 77.205) == "28.60_77.20"

    def test_truncates_not_rounds_high_precision_input(self):
        assert get_grid_key(28.5999999, 77.1999999) == "28.59_77.19"

    def test_handles_negative_coordinates(self):
        assert get_grid_key(-77.205, -28.605) == "-77.20_-28.60"

    def test_zero_values_format_with_two_decimals(self):
        assert get_grid_key(0.0, 0.0) == "0.00_0.00"

    def test_pads_integer_inputs_to_two_decimals(self):
        assert get_grid_key(28.6, 77.2) == "28.60_77.20"


class TestTextureClassFromFractions:
    def test_classifies_each_usda_texture_class(self):
        cases = {
            (20, 40, 40): "loam",
            (10, 65, 25): "sandy loam",
            (50, 25, 25): "clay",
            (45, 10, 45): "silty clay",
            (40, 50, 10): "sandy clay",
            (15, 20, 65): "silt loam",
            (5, 5, 90): "silt",
            (5, 80, 15): "loamy sand",
            (5, 90, 5): "sand",
            (30, 35, 35): "clay loam",
            (32, 10, 58): "silty clay loam",
            (25, 60, 15): "sandy clay loam",
        }
        for (clay, sand, silt), expected in cases.items():
            assert texture_class_from_fractions(clay, sand, silt) == expected

    def test_accepts_float_fractions_that_sum_to_100(self):
        assert texture_class_from_fractions(19.5, 40.0, 40.5) == "loam"

    def test_accepts_fractions_that_sum_to_within_one_percent(self):
        assert texture_class_from_fractions(47.5, 10.6, 42.0) == "silty clay"

    def test_rejects_negative_fraction(self):
        try:
            texture_class_from_fractions(-1.0, 60.0, 41.0)
        except ValueError as exc:
            assert "negative" in str(exc)
        else:
            raise AssertionError("expected ValueError for negative fraction")

    def test_rejects_fractions_not_summing_to_100(self):
        try:
            texture_class_from_fractions(10.0, 10.0, 10.0)
        except ValueError as exc:
            assert "sum to 100" in str(exc)
        else:
            raise AssertionError("expected ValueError for fractions not summing to 100")
