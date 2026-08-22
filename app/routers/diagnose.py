import os
import uuid
from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.config import settings
from app.deps import get_db
from app.models.diagnostic import DiagnosticRecord
from app.schemas.diagnose import DiagnoseResponse, DiagnosisPrediction
from app.services import vision_inference
from fastapi import Depends
from sqlalchemy.orm import Session

router = APIRouter(prefix="/v1/diagnose", tags=["diagnose"])

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _validate_upload(file: UploadFile) -> tuple[str, bytes]:
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "invalid_file_type",
                "allowed": list(ALLOWED_CONTENT_TYPES),
                "max_size_mb": settings.max_upload_size_mb,
            },
        )

    content = file.file.read()
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "invalid_file_type",
                "allowed": list(ALLOWED_CONTENT_TYPES),
                "max_size_mb": settings.max_upload_size_mb,
            },
        )

    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "empty_file"},
        )

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        ext = ".jpg"

    return ext, content


def _save_upload(ext: str, content: bytes) -> str:
    os.makedirs(settings.storage_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(settings.storage_dir, filename)
    with open(filepath, "wb") as f:
        f.write(content)
    return filepath


def _derive_crop(class_name: str) -> str:
    if "___" in class_name:
        crop_part = class_name.split("___")[0]
    elif "__" in class_name:
        crop_part = class_name.split("__")[0]
    else:
        crop_part = class_name.split("_")[0]
    crop_part = crop_part.replace("_", " ").replace(",", "").replace("(", "").replace(")", "")
    return crop_part.strip().lower()


@router.post("", response_model=DiagnoseResponse)
async def diagnose(file: UploadFile = File(...), db: Session = Depends(get_db)):
    ext, content = _validate_upload(file)
    image_path = _save_upload(ext, content)

    try:
        result = await vision_inference.diagnose_image(content)
    except Exception as e:
        if os.path.exists(image_path):
            os.remove(image_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "inference_failed", "message": str(e)},
        )

    predicted_class = result["predicted_class"]
    confidence = result["confidence"]
    top3 = result["top3"]

    record = DiagnosticRecord(
        image_path=image_path,
        predicted_class=predicted_class,
        confidence=confidence,
        top3=top3,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    crop = _derive_crop(predicted_class)

    return DiagnoseResponse(
        diagnostic_id=record.id,
        crop=crop,
        image_path=image_path,
        top3=[DiagnosisPrediction(**item) for item in top3],
    )