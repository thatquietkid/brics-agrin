"""Day 2 environmental aggregator: SoilGrids + Open-Meteo fetchers backed by a Postgres cache."""

import math
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.cache import SoilCache, WeatherCache


class SoilGridsError(Exception):
    """Raised when the SoilGrids upstream cannot be reached or returns an error."""


class OpenMeteoError(Exception):
    """Raised when the Open-Meteo upstream cannot be reached or returns an error."""


def get_grid_key(lat: float, long: float) -> str:
    """Return the cache grid key: lat/long truncated to 2 decimals, joined by '_'.

    Truncation (not rounding) gives deterministic cells of ~1.1km, e.g. 28.60_77.20.
    """
    lat_key = math.trunc(lat * 100) / 100
    long_key = math.trunc(long * 100) / 100
    return f"{lat_key:.2f}_{long_key:.2f}"


def texture_class_from_fractions(clay: float, sand: float, silt: float) -> str:
    """Return the USDA soil textural class for clay/sand/silt percentages.

    Boundary rules follow Soil Science Division Staff (2017), Soil Survey
    Manual, USDA Handbook 18, Ch. 3.
    """
    clay, sand, silt = float(clay), float(sand), float(silt)
    if any(v < 0 for v in (clay, sand, silt)):
        raise ValueError(f"fractions must be non-negative, got clay={clay} sand={sand} silt={silt}")
    if not math.isclose(clay + sand + silt, 100.0, abs_tol=1.0):
        raise ValueError(f"clay + sand + silt must sum to 100, got {clay + sand + silt}")

    def is_sand():
        return sand > 85 and (silt + 1.5 * clay) < 15

    def is_loamy_sand():
        return 70 <= sand <= 90 and (silt + 1.5 * clay) >= 15 and (silt + 2 * clay) < 30

    def is_sandy_loam():
        return (7 <= clay < 20 and sand > 52 and (silt + 2 * clay) >= 30) or (
            clay < 7 and silt < 50 and (silt + 2 * clay) >= 30
        )

    def is_loam():
        return 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52

    def is_silt_loam():
        return (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12)

    def is_silt():
        return clay < 12 and silt >= 80

    def is_sandy_clay_loam():
        return 20 <= clay < 35 and sand > 45 and silt < 28

    def is_clay_loam():
        return 27 <= clay < 40 and 20 < sand <= 45

    def is_silty_clay_loam():
        return 27 <= clay < 40 and sand <= 20

    def is_sandy_clay():
        return clay >= 35 and sand > 45

    def is_silty_clay():
        return clay >= 40 and silt >= 40

    def is_clay():
        return clay >= 40 and sand <= 45 and silt < 40

    checks = (
        ("sand", is_sand),
        ("loamy sand", is_loamy_sand),
        ("sandy loam", is_sandy_loam),
        ("loam", is_loam),
        ("silt loam", is_silt_loam),
        ("silt", is_silt),
        ("sandy clay loam", is_sandy_clay_loam),
        ("clay loam", is_clay_loam),
        ("silty clay loam", is_silty_clay_loam),
        ("sandy clay", is_sandy_clay),
        ("silty clay", is_silty_clay),
        ("clay", is_clay),
    )
    for name, check in checks:
        if check():
            return name
    raise ValueError(f"unclassifiable texture for clay={clay} sand={sand} silt={silt}")


SOIL_PROPERTIES = ["phh2o", "soc", "nitrogen", "clay", "sand", "silt"]
SOIL_DEPTH = "0-5cm"


async def _get_with_retry(
    url: str, params: dict, *, error_cls: type[Exception]
) -> httpx.Response:
    """GET `url` with a 10s timeout and one retry on transient failure.

    Raises `error_cls` when both attempts fail (connect error or 5xx).
    Non-5xx statuses (e.g. 4xx) are returned as-is; callers decide.
    """
    last_error: Exception | None = None
    for _ in range(2):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, params=params)
            if resp.status_code < 500:
                return resp
            last_error = httpx.HTTPStatusError(
                f"upstream returned HTTP {resp.status_code}",
                request=resp.request,
                response=resp,
            )
        except httpx.HTTPError as exc:
            last_error = exc
    raise error_cls(f"request failed after 2 attempts: {last_error}") from last_error


DEFAULT_SOIL_DATA = {
    "ph": 6.5,
    "organic_carbon_percent": 0.75,
    "nitrogen_ppm": 650.0,
    "texture": "sandy loam",
}

DEFAULT_PROPERTY_VALUES = {
    "clay": 15.0,       # 15%
    "sand": 60.0,       # 60%
    "silt": 25.0,       # 25%
    "phh2o": 6.5,       # pH 6.5
    "soc": 7.5,         # 7.5 g/kg -> 0.75%
    "nitrogen": 0.65,   # 0.65 g/kg -> 650 ppm
}

# Terminal graceful-degradation payload for weather (matches the normalized
# Open-Meteo shape). Labeled degraded=True when served; never persisted.
DEFAULT_WEATHER_DATA = {
    "temperature_c": 25.0,
    "humidity_percent": None,
    "rainfall_mm": 0.0,
    "soil_moisture_percent": None,
    "et0_mm": 4.0,
    "daily_forecast": [],
}


def _normalize_soil_response(data: dict) -> dict:
    layers = {layer["name"]: layer for layer in data.get("properties", {}).get("layers", [])}

    d_factors = {"phh2o": 10, "soc": 10, "nitrogen": 100, "clay": 10, "sand": 10, "silt": 10}

    def mean_value(prop: str) -> float:
        layer = layers.get(prop)
        default_val = DEFAULT_PROPERTY_VALUES.get(prop, 10.0)
        if layer is None:
            return default_val
        depths = layer.get("depths", [])
        if not depths:
            return default_val
        values = depths[0].get("values", {})
        mean = values.get("mean")
        if mean is None:
            return default_val
        d_factor = layer.get("unit_measure", {}).get("d_factor") or d_factors.get(prop, 10)
        return mean / d_factor

    clay = mean_value("clay")
    sand = mean_value("sand")
    silt = mean_value("silt")

    tot = clay + sand + silt
    if tot > 0 and not math.isclose(tot, 100.0, abs_tol=1.0):
        clay = (clay / tot) * 100.0
        sand = (sand / tot) * 100.0
        silt = (silt / tot) * 100.0

    try:
        texture = texture_class_from_fractions(clay, sand, silt)
    except Exception:
        texture = "sandy loam"

    return {
        "ph": round(mean_value("phh2o"), 2),
        "organic_carbon_percent": round(mean_value("soc") / 10, 2),  # g/kg -> %
        "nitrogen_ppm": round(mean_value("nitrogen") * 1000, 2),  # g/kg -> mg/kg
        "texture": texture,
    }


async def fetch_soil(lat: float, long: float) -> dict:
    """Fetch soil properties for a point from the SoilGrids v2 REST API.

    Raises `SoilGridsError` when the upstream cannot be reached, returns a
    non-200 status, or responds 200 with null means for every requested
    property (treated as "no data here", so callers fall back to WCS /
    stale cache / labeled defaults instead of persisting substituted
    values as if they were real measurements).
    """
    url = f"{settings.soilgrids_base_url}/properties/query"
    params = {
        "lon": long,
        "lat": lat,
        "property": SOIL_PROPERTIES,
        "depth": SOIL_DEPTH,
        "value": "mean",
    }
    resp = await _get_with_retry(url, params, error_cls=SoilGridsError)
    if resp.status_code != 200:
        raise SoilGridsError(f"SoilGrids returned HTTP {resp.status_code}")
    data = resp.json()
    layers = data.get("properties", {}).get("layers", [])
    means = [
        layer.get("depths", [{}])[0].get("values", {}).get("mean")
        if layer.get("depths")
        else None
        for layer in layers
    ]
    if means and all(m is None for m in means):
        raise SoilGridsError("SoilGrids returned null means for all requested properties")
    return _normalize_soil_response(data)


WCS_BASE_URL = "https://maps.isric.org/mapserv"
WCS_PROJ = "+proj=igh +lon_0=0 +datum=WGS84 +no_defs"
# mapped units -> conventional, matching the REST API's unit_measure.d_factor
WCS_CONVERSION = {
    "phh2o": 10.0,  # pH*10 -> pH
    "soc": 10.0,  # dg/kg -> g/kg
    "nitrogen": 100.0,  # cg/kg -> g/kg
    "clay": 10.0,  # g/kg -> %
    "sand": 10.0,  # g/kg -> %
    "silt": 10.0,  # g/kg -> %
}


def _project_to_homolosine(lat: float, long: float) -> tuple[float, float]:
    from rasterio.warp import transform

    xs, ys = transform("EPSG:4326", WCS_PROJ, [long], [lat])
    return float(xs[0]), float(ys[0])


def _wcs_pixel_value(data: bytes) -> float:
    from rasterio.io import MemoryFile

    with MemoryFile(data) as mf:
        with mf.open() as ds:
            arr = ds.read(1)
            nodata = ds.nodata
    value = float(arr.flat[0])
    if nodata is not None and value == nodata:
        raise SoilGridsError("WCS returned nodata for requested pixel")
    return value


async def fetch_soil_wcs(lat: float, long: float) -> dict:
    """Fetch soil properties from the SoilGrids legacy WCS mapserver.

    Fallback used only when the v2 REST API is down. Queries one 250m pixel
    per property via GetCoverage and reads the GeoTIFF with rasterio.

    Raises `SoilGridsError` when the upstream cannot be reached or rasterio
    is not installed.
    """
    try:
        x, y = _project_to_homolosine(lat, long)
    except ImportError as exc:
        raise SoilGridsError("WCS fallback requires the 'rasterio' package") from exc

    bbox = f"{x - 125:.0f},{y - 125:.0f},{x + 125:.0f},{y + 125:.0f}"
    values: dict[str, float] = {}
    for prop in SOIL_PROPERTIES:
        params = {
            "map": f"/map/{prop}.map",
            "SERVICE": "WCS",
            "VERSION": "1.0.0",
            "REQUEST": "GetCoverage",
            "COVERAGE": f"{prop}_{SOIL_DEPTH}_mean",
            "CRS": "urn:ogc:def:crs:EPSG::152160",
            "BBOX": bbox,
            "RESX": "250",
            "RESY": "250",
            "FORMAT": "GEOTIFF_INT16",
        }
        resp = await _get_with_retry(WCS_BASE_URL, params, error_cls=SoilGridsError)
        if resp.status_code != 200:
            raise SoilGridsError(f"WCS returned HTTP {resp.status_code} for {prop}")
        values[prop] = _wcs_pixel_value(resp.content)

    clay = values["clay"] / WCS_CONVERSION["clay"]
    sand = values["sand"] / WCS_CONVERSION["sand"]
    silt = values["silt"] / WCS_CONVERSION["silt"]
    return {
        "ph": round(values["phh2o"] / WCS_CONVERSION["phh2o"], 2),
        "organic_carbon_percent": round(values["soc"] / WCS_CONVERSION["soc"] / 10, 2),
        "nitrogen_ppm": round(values["nitrogen"] / WCS_CONVERSION["nitrogen"] * 1000, 2),
        "texture": texture_class_from_fractions(clay, sand, silt),
    }


def _normalize_weather_response(data: dict) -> dict:
    daily = data["daily"]
    dates = daily["time"]
    tmax = daily["temperature_2m_max"]
    tmin = daily["temperature_2m_min"]
    precip = daily["precipitation_sum"]
    et0 = daily["et0_fao_evapotranspiration_sum"]

    daily_forecast = [
        {
            "date": date,
            "temperature_min_c": tmin[i],
            "temperature_max_c": tmax[i],
            "precipitation_mm": precip[i],
            "et0_mm": et0[i],
        }
        for i, date in enumerate(dates)
    ]
    mean_temp = sum((tmax[i] + tmin[i]) / 2 for i in range(len(dates))) / len(dates)
    return {
        "temperature_c": round(mean_temp, 2),
        "humidity_percent": None,
        "rainfall_mm": round(sum(precip), 2),
        "soil_moisture_percent": None,
        "et0_mm": round(sum(et0), 2),
        "daily_forecast": daily_forecast,
    }


def get_cached_soil(db: Session, grid_key: str) -> SoilCache | None:
    """Return the most recent non-expired soil cache row for `grid_key`, if any."""
    stmt = (
        select(SoilCache)
        .where(SoilCache.grid_key == grid_key, SoilCache.expires_at > func.now())
        .order_by(SoilCache.fetched_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def get_stale_soil(db: Session, grid_key: str) -> SoilCache | None:
    """Return the most recent soil cache row for `grid_key` regardless of expiry.

    Used only as graceful degradation when live upstreams are unreachable.
    """
    stmt = (
        select(SoilCache)
        .where(SoilCache.grid_key == grid_key)
        .order_by(SoilCache.fetched_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def get_cached_weather(db: Session, grid_key: str) -> WeatherCache | None:
    """Return the most recent non-expired weather cache row for `grid_key`, if any."""
    stmt = (
        select(WeatherCache)
        .where(WeatherCache.grid_key == grid_key, WeatherCache.expires_at > func.now())
        .order_by(WeatherCache.fetched_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def get_stale_weather(db: Session, grid_key: str) -> WeatherCache | None:
    """Return the most recent weather cache row for `grid_key` regardless of expiry."""
    stmt = (
        select(WeatherCache)
        .where(WeatherCache.grid_key == grid_key)
        .order_by(WeatherCache.fetched_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def upsert_soil_cache(
    db: Session, lat: float, long: float, grid_key: str, payload: dict
) -> SoilCache:
    """Write-through upsert: delete existing soil rows for `grid_key`, insert fresh.

    Keeps exactly one live row per grid cell (no unique constraint in migration
    0001, so delete-then-insert is used instead of ON CONFLICT).
    """
    db.query(SoilCache).filter(SoilCache.grid_key == grid_key).delete()
    row = SoilCache(
        lat=lat,
        long=long,
        grid_key=grid_key,
        payload=payload,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.soil_cache_ttl_days),
    )
    db.add(row)
    db.commit()
    return row


def upsert_weather_cache(
    db: Session, lat: float, long: float, grid_key: str, payload: dict
) -> WeatherCache:
    """Write-through upsert: delete existing weather rows for `grid_key`, insert fresh."""
    db.query(WeatherCache).filter(WeatherCache.grid_key == grid_key).delete()
    row = WeatherCache(
        lat=lat,
        long=long,
        grid_key=grid_key,
        payload=payload,
        expires_at=datetime.now(timezone.utc)
        + timedelta(hours=settings.weather_cache_ttl_hours),
    )
    db.add(row)
    db.commit()
    return row


async def get_environment(db: Session, lat: float, long: float) -> dict:
    """Assemble the environment payload with layered graceful degradation.

    Per section (soil / weather):
    1. Fresh cache hit -> serve (`cached=True`).
    2. Cache miss -> live fetch; on success serve and persist (`cached=False`).
    3. Live fetch failure -> serve most recent cached row regardless of expiry,
       labeled `stale=True`.
    4. No cached row at all -> serve labeled static defaults (`degraded=True`),
       never persisted, so a transient outage cannot poison the cache.

    Raises nothing for upstream failures; only infrastructure errors (e.g. the
    database being down) propagate to the caller.
    """
    grid_key = get_grid_key(lat, long)

    soil_row = get_cached_soil(db, grid_key)
    if soil_row is not None:
        soil = dict(soil_row.payload)
        soil_cached, soil_stale, soil_degraded = True, False, False
    else:
        soil = None
        try:
            soil = await fetch_soil(lat, long)
        except SoilGridsError:
            try:
                soil = await fetch_soil_wcs(lat, long)
            except SoilGridsError:
                pass
        if soil is not None:
            upsert_soil_cache(db, lat, long, grid_key, soil)
            soil_cached, soil_stale, soil_degraded = False, False, False
        else:
            stale_row = get_stale_soil(db, grid_key)
            if stale_row is not None:
                soil = dict(stale_row.payload)
                soil_cached, soil_stale, soil_degraded = True, True, False
            else:
                soil = dict(DEFAULT_SOIL_DATA)
                soil_cached, soil_stale, soil_degraded = False, False, True

    weather_row = get_cached_weather(db, grid_key)
    if weather_row is not None:
        weather = dict(weather_row.payload)
        weather_cached, weather_stale, weather_degraded = True, False, False
    else:
        try:
            weather = await fetch_weather(lat, long)
            upsert_weather_cache(db, lat, long, grid_key, weather)
            weather_cached, weather_stale, weather_degraded = False, False, False
        except OpenMeteoError:
            stale_row = get_stale_weather(db, grid_key)
            if stale_row is not None:
                weather = dict(stale_row.payload)
                weather_cached, weather_stale, weather_degraded = True, True, False
            else:
                weather = dict(DEFAULT_WEATHER_DATA)
                weather_cached, weather_stale, weather_degraded = False, False, True

    return {
        "lat": lat,
        "long": long,
        "grid_key": grid_key,
        "soil": {
            **soil,
            "cached": soil_cached,
            "stale": soil_stale,
            "degraded": soil_degraded,
        },
        "weather": {
            **weather,
            "cached": weather_cached,
            "stale": weather_stale,
            "degraded": weather_degraded,
        },
        "fetched_at": datetime.now(timezone.utc),
    }


async def fetch_weather(lat: float, long: float) -> dict:
    """Fetch a 7-day forecast (temperature, rainfall, ET0) from Open-Meteo.

    Raises `OpenMeteoError` when the upstream cannot be reached.
    """
    url = f"{settings.open_meteo_base_url}/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": long,
        "daily": [
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "et0_fao_evapotranspiration_sum",
        ],
        "forecast_days": 7,
        "timezone": "UTC",
    }
    resp = await _get_with_retry(url, params, error_cls=OpenMeteoError)
    if resp.status_code != 200:
        raise OpenMeteoError(f"Open-Meteo returned HTTP {resp.status_code}")
    return _normalize_weather_response(resp.json())
