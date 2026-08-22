from pydantic import BaseModel, ConfigDict, Field
from uuid import UUID


class DiagnosisPrediction(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    class_name: str = Field(alias="class")
    confidence: float = Field(ge=0.0, le=1.0)


class DiagnoseResponse(BaseModel):
    diagnostic_id: UUID
    crop: str
    image_path: str
    top3: list[DiagnosisPrediction]