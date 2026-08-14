from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Query

from app.schemas.public import (
    DiseaseAlertRequest,
    DiseaseAlertResponse,
    SoilModelsResponse,
)

router = APIRouter(prefix="/v1/public", tags=["public"])


@router.get("/soil-models", response_model=SoilModelsResponse)
async def soil_models(region: str = Query(...)):
    return SoilModelsResponse(
        region=region,
        soil_health={
            "organic_carbon_percent": 0.58,
            "ph": 6.4,
            "nitrogen_ppm": 135,
            "texture": "silty loam",
        },
        generated_at=datetime.now(timezone.utc),
    )


@router.post("/disease-alerts", response_model=DiseaseAlertResponse)
async def disease_alerts(request: DiseaseAlertRequest):
    return DiseaseAlertResponse(id=uuid4(), status="received", received=request)
