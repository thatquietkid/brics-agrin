from pydantic import BaseModel, ConfigDict, Field


class DiagnosisPrediction(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    class_name: str = Field(alias="class")
    confidence: float = Field(ge=0.0, le=1.0)


class DiagnoseResponse(BaseModel):
    crop: str
    top3: list[DiagnosisPrediction]
