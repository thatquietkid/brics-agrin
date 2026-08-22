import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.deps import get_db
from app.models.advisory import AdvisoryRecord
from app.models.diagnostic import DiagnosticRecord
from app.schemas.advisory import AdvisoryRequest, AdvisoryResponse
from app.services import environmental_aggregator, rag_advisory
from app.services.environmental_aggregator import OpenMeteoError, SoilGridsError
from app.services.rag_advisory import GroqError, QdrantError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/advisory", tags=["advisory"])


@router.post("", response_model=AdvisoryResponse)
async def generate_advisory(request: AdvisoryRequest, db: Session = Depends(get_db)):
    # 1. Diagnostic record lookup if diagnostic_id provided
    diag_record: DiagnosticRecord | None = None
    diag_data: dict | None = None

    if request.diagnostic_id:
        try:
            diag_uuid = UUID(request.diagnostic_id)
            diag_record = db.query(DiagnosticRecord).filter(DiagnosticRecord.id == diag_uuid).first()
            if not diag_record:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error": "diagnostic_record_not_found", "diagnostic_id": request.diagnostic_id},
                )
            diag_data = {
                "predicted_class": diag_record.predicted_class,
                "confidence": float(diag_record.confidence) if diag_record.confidence is not None else None,
                "top3": diag_record.top3,
            }
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"error": "invalid_diagnostic_id_format"},
            )

    # 2. Check cached advisory_records in DB
    query = db.query(AdvisoryRecord).filter(AdvisoryRecord.language == request.language)
    if diag_record:
        query = query.filter(AdvisoryRecord.diagnostic_id == diag_record.id)
    else:
        # Match coordinates within 0.005 degrees (~500m)
        query = query.filter(
            func.abs(AdvisoryRecord.lat - request.lat) < 0.005,
            func.abs(AdvisoryRecord.long - request.long) < 0.005,
        )

    cached_record = query.order_by(AdvisoryRecord.created_at.desc()).first()
    if cached_record and isinstance(getattr(cached_record, "advisory_text", None), str):
        context_payload = cached_record.context_payload or {}
        fao_chunks = context_payload.get("fao_guidance", [])
        sources = [c["source_doc"] for c in fao_chunks if isinstance(c, dict) and "source_doc" in c]

        return AdvisoryResponse(
            advisory_id=str(cached_record.id),
            crop=request.crop or context_payload.get("crop", "general"),
            advisory=cached_record.advisory_text or "",
            language=cached_record.language,
            created_at=cached_record.created_at or datetime.now(timezone.utc),
            sources=list(set(sources)),
            context_summary=context_payload,
        )

    # 3. Fetch environmental data
    try:
        env_data = await environmental_aggregator.get_environment(lat=request.lat, long=request.long, db=db)
    except (SoilGridsError, OpenMeteoError) as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "environmental_data_unavailable", "detail": str(e)},
        )

    # 4. Generate RAG advisory
    try:
        rag_result = await rag_advisory.generate_farmer_advisory(
            lat=request.lat,
            long=request.long,
            env_data=env_data,
            diag_data=diag_data,
            crop=request.crop,
            language=request.language,
        )
    except (GroqError, QdrantError) as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "advisory_service_unavailable", "detail": str(e)},
        )

    # 5. Persist record to DB
    record = AdvisoryRecord(
        lat=request.lat,
        long=request.long,
        diagnostic_id=diag_record.id if diag_record else None,
        context_payload=rag_result["context_payload"],
        advisory_text=rag_result["advisory"],
        language=request.language,
    )
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to persist advisory record: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "advisory_persistence_failed", "detail": str(e)},
        )

    return AdvisoryResponse(
        advisory_id=str(record.id),
        crop=rag_result["crop"],
        advisory=rag_result["advisory"],
        language=record.language,
        created_at=record.created_at or datetime.now(timezone.utc),
        sources=rag_result["sources"],
        context_summary=rag_result["context_payload"],
    )
