from datetime import datetime, timezone

from fastapi import APIRouter

from app.schemas.advisory import AdvisoryRequest, AdvisoryResponse

router = APIRouter(prefix="/v1/advisory", tags=["advisory"])

STATIC_ADVISORY = (
    "Based on current soil and weather conditions, irrigate lightly every 3 days, "
    "apply nitrogen top dressing within the week, and monitor for pest pressure."
)


@router.post("", response_model=AdvisoryResponse)
async def generate_advisory(request: AdvisoryRequest):
    return AdvisoryResponse(
        advisory=STATIC_ADVISORY,
        language=request.language,
        created_at=datetime.now(timezone.utc),
    )
