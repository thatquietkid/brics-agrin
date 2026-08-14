from datetime import datetime

from pydantic import BaseModel


class SoilSample(BaseModel):
    ph: float | None = None
    organic_carbon_percent: float | None = None
    nitrogen_ppm: float | None = None
    texture: str | None = None


class WeatherSample(BaseModel):
    temperature_c: float | None = None
    humidity_percent: float | None = None
    rainfall_mm: float | None = None
    soil_moisture_percent: float | None = None


class EnvironmentResponse(BaseModel):
    lat: float
    long: float
    soil: SoilSample
    weather: WeatherSample
    fetched_at: datetime
