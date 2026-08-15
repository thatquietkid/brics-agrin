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
    public_api_key: str = "dev_dpg_placeholder_key"
    soilgrids_base_url: str = "https://rest.isric.org/soilgrids/v2.0"
    open_meteo_base_url: str = "https://api.open-meteo.com"
    weather_cache_ttl_hours: int = 3
    soil_cache_ttl_days: int = 30


settings = Settings()
