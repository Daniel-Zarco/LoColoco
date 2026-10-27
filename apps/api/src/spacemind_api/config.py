from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SPACEMIND_",
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SpaceMind API"
    environment: str = "development"
    api_version: str = "0.1.0"
    schema_version: str = "0.1.0"
    database_url: str = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
    cors_origins: str = "http://localhost:4200,http://localhost:8080"
    catalog_path: str = "data/catalog/furniture-catalog.json"
    max_rooms_per_plan: int = Field(default=10, gt=0)
    max_furniture_per_plan: int = Field(default=50, gt=0)
    min_diversity_mm: int = Field(default=300, gt=0)
    default_solve_seconds: int = Field(default=90, gt=0, le=120)
    max_solve_seconds: int = Field(default=120, gt=0, le=120)
    poll_after_ms: int = Field(default=1000, ge=100)

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
