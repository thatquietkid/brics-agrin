from fastapi import APIRouter, File, UploadFile

from app.schemas.diagnose import DiagnoseResponse, DiagnosisPrediction

router = APIRouter(prefix="/v1/diagnose", tags=["diagnose"])

MOCK_TOP3 = [
    {"class_name": "Yellow Rust", "confidence": 0.87},
    {"class_name": "Leaf Blight", "confidence": 0.09},
    {"class_name": "Healthy", "confidence": 0.04},
]


@router.post("", response_model=DiagnoseResponse)
async def diagnose(file: UploadFile = File(...)):
    return DiagnoseResponse(
        crop="wheat", top3=[DiagnosisPrediction(**item) for item in MOCK_TOP3]
    )
