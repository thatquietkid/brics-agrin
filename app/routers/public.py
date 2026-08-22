from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import require_public_access
from app.data.regions import BRICS_REGIONS
from app.deps import get_db
from app.models.public_alert import PublicDiseaseAlert
from app.schemas.public import (
    DiseaseAlertRequest,
    DiseaseAlertResponse,
    SoilModelsResponse,
)
from app.services.environmental_aggregator import get_grid_key
from app.services.public_soil import aggregate_soil_for_region
from app.services.taxonomy import matches_known_taxonomy

router = APIRouter(prefix="/v1/public", tags=["public-dpg"])


@router.get("/soil-models", response_model=SoilModelsResponse)
async def soil_models(
    region: str = Query(..., min_length=1, max_length=32),
    agency: str = Depends(require_public_access),
    db: Session = Depends(get_db),
):
    try:
        result = aggregate_soil_for_region(db, region)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "invalid_region",
                "valid_regions": sorted(BRICS_REGIONS),
            },
        ) from exc
    return SoilModelsResponse(generated_at=datetime.now(timezone.utc), **result)


@router.post("/disease-alerts", status_code=201, response_model=DiseaseAlertResponse)
async def disease_alerts(
    request: DiseaseAlertRequest,
    agency: str = Depends(require_public_access),
    db: Session = Depends(get_db),
):
    alert = PublicDiseaseAlert(
        submitted_by=agency,
        crop=request.crop,
        disease=request.disease,
        lat=request.location.lat,
        long=request.location.long,
        grid_key=get_grid_key(request.location.lat, request.location.long),
        severity=request.severity,
        notes=request.notes,
        image_url=str(request.image_url) if request.image_url else None,
        matches_known_taxonomy=matches_known_taxonomy(request.crop, request.disease),
        reported_at=request.reported_at,
    )
    db.add(alert)
    db.commit()

    return DiseaseAlertResponse(
        id=alert.id, status="received", received_at=datetime.now(timezone.utc)
    )
