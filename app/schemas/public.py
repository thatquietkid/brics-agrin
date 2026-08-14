from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class GeoLocation(BaseModel):
    lat: float = Field(ge=-90, le=90)
    long: float = Field(ge=-180, le=180)


class SoilModelsResponse(BaseModel):
    region: str
    soil_health: dict
    generated_at: datetime


class DiseaseAlertRequest(BaseModel):
    crop: str
    disease: str
    location: GeoLocation
    severity: str
    notes: str | None = None


class DiseaseAlertResponse(BaseModel):
    id: UUID
    status: str
    received: DiseaseAlertRequest
