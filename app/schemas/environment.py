from datetime import datetime

from pydantic import BaseModel, Field


class EnvironmentQuery(BaseModel):
    lat: float = Field(ge=-90, le=90)
    long: float = Field(ge=-180, le=180)


class SoilSample(BaseModel):
    ph: float | None = None
    organic_carbon_percent: float | None = None
    nitrogen_ppm: float | None = None
    texture: str | None = None
    cached: bool = False
    stale: bool = False
    degraded: bool = False


class DailyForecast(BaseModel):
    date: str
    temperature_min_c: float
    temperature_max_c: float
    precipitation_mm: float
    et0_mm: float


class WeatherSample(BaseModel):
    temperature_c: float | None = None
    humidity_percent: float | None = None
    rainfall_mm: float | None = None
    soil_moisture_percent: float | None = None
    et0_mm: float | None = None
    daily_forecast: list[DailyForecast] = []
    cached: bool = False
    stale: bool = False
    degraded: bool = False


class EnvironmentResponse(BaseModel):
    lat: float
    long: float
    soil: SoilSample
    weather: WeatherSample
    fetched_at: datetime
