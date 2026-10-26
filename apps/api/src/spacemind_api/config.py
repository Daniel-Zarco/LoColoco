from functools import lru_cache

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
    database_url: str = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
    cors_origins: str = "http://localhost:4200,http://localhost:8080"

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
