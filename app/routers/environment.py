from datetime import datetime, timezone

from fastapi import APIRouter, Query

from app.schemas.environment import EnvironmentResponse, SoilSample, WeatherSample

router = APIRouter(prefix="/v1/environment", tags=["environment"])


@router.get("", response_model=EnvironmentResponse)
async def get_environment(
    lat: float = Query(ge=-90, le=90),
    long: float = Query(ge=-180, le=180),
):
    return EnvironmentResponse(
        lat=lat,
        long=long,
        soil=SoilSample(
            ph=6.5,
            organic_carbon_percent=0.6,
            nitrogen_ppm=140,
            texture="loam",
        ),
        weather=WeatherSample(
            temperature_c=28.4,
            humidity_percent=64.0,
            rainfall_mm=12.5,
            soil_moisture_percent=38.0,
        ),
        fetched_at=datetime.now(timezone.utc),
    )
