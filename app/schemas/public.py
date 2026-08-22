from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, field_validator


class GeoLocation(BaseModel):
    lat: float = Field(ge=-90, le=90)
    long: float = Field(ge=-180, le=180)


class SoilAggregate(BaseModel):
    mean: float
    min: float
    max: float


class SoilAggregates(BaseModel):
    ph: SoilAggregate
    organic_carbon_percent: SoilAggregate
    nitrogen_ppm: SoilAggregate
    texture_mode: str


class SoilModelsResponse(BaseModel):
    region: str
    region_name: str
    sample_count: int
    aggregates: SoilAggregates | None = None
    note: str | None = None
    generated_at: datetime


class DiseaseAlertRequest(BaseModel):
    crop: str = Field(min_length=1, max_length=64)
    disease: str = Field(min_length=1, max_length=128)
    location: GeoLocation
    severity: Literal["low", "medium", "high", "critical"]
    notes: str | None = Field(default=None, max_length=1000)
    image_url: HttpUrl | None = None
    reported_at: datetime | None = None

    @field_validator("crop", "disease", "severity", mode="before")
    @classmethod
    def _normalize_text(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value


class DiseaseAlertResponse(BaseModel):
    id: UUID
    status: str
    received_at: datetime
