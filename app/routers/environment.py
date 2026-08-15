from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas.environment import EnvironmentResponse
from app.services import environmental_aggregator

router = APIRouter(prefix="/v1/environment", tags=["environment"])


@router.get("", response_model=EnvironmentResponse)
async def read_environment(
    lat: float = Query(ge=-90, le=90),
    long: float = Query(ge=-180, le=180),
    db: Session = Depends(get_db),
):
    try:
        data = await environmental_aggregator.get_environment(db, lat, long)
    except environmental_aggregator.SoilGridsError as exc:
        raise HTTPException(
            status_code=503, detail={"error": "soilgrids_unavailable"}
        ) from exc
    except environmental_aggregator.OpenMeteoError as exc:
        raise HTTPException(
            status_code=503, detail={"error": "open_meteo_unavailable"}
        ) from exc
    return EnvironmentResponse(**data)
