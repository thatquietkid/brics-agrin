from datetime import datetime

from pydantic import BaseModel


class AdvisoryRequest(BaseModel):
    lat: float
    long: float
    language: str = "en"
    crop: str | None = None
    context: dict | None = None


class AdvisoryResponse(BaseModel):
    advisory: str
    language: str
    created_at: datetime
