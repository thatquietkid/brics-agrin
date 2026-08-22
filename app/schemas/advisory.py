from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AdvisoryRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90, description="Latitude of the field location (-90 to 90)")
    long: float = Field(..., ge=-180, le=180, description="Longitude of the field location (-180 to 180)")
    diagnostic_id: str | None = Field(default=None, description="Optional diagnostic record UUID from /v1/diagnose")
    crop: str | None = Field(default=None, description="Optional crop name (e.g., tomato, potato, corn)")
    language: str = Field(default="en", description="Target ISO language code (e.g., en, hi, pt, zh, es)")


class AdvisoryResponse(BaseModel):
    advisory_id: str
    crop: str
    advisory: str
    language: str
    created_at: datetime
    sources: list[str] = []
    context_summary: dict = {}
