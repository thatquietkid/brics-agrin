from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    storage_dir: str = "storage"
    database_url: str = (
        "postgresql+psycopg2://agrin:agrin_dev_password@localhost:5432/agrin"
    )
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    public_api_keys: str = ""
    public_rate_limit_per_minute: int = 60
    soilgrids_base_url: str = "https://rest.isric.org/soilgrids/v2.0"
    open_meteo_base_url: str = "https://api.open-meteo.com"
    weather_cache_ttl_hours: int = 3
    soil_cache_ttl_days: int = 30
    vision_model_path: str = str(Path(__file__).parent / "ml_models" / "plant_disease_resnet_model.onnx")
    vision_labels_path: str = str(Path(__file__).parent / "ml_models" / "class_names.json")
    max_upload_size_mb: int = 10
    confidence_floor: float = 0.0
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    qdrant_collection: str = "fao_advisories"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    default_language: str = "en"
    cors_origins: List[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
    ]


settings = Settings()
