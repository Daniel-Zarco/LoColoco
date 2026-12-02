from functools import lru_cache

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LOCOLOCO_",
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LoColoco API"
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
    demo_mode: bool = False
    demo_session_header: str = "X-Demo-Session"
    demo_admin_token: str | None = None
    demo_max_active_jobs: int = Field(default=1, ge=1)
    demo_global_queue_limit: int = Field(default=2, ge=1)
    demo_jobs_per_hour: int = Field(default=20, ge=1)
    demo_max_sessions: int = Field(default=200, ge=1)
    candidate_limit_per_item: int = Field(default=30, ge=1)
    candidate_limit_total: int = Field(default=600, ge=1)

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        legacy_env = EnvSettingsSource(settings_cls, env_prefix="SPACEMIND_")
        legacy_dotenv = DotEnvSettingsSource(
            settings_cls,
            env_file=(".env", ".env.local"),
            env_file_encoding="utf-8",
            env_prefix="SPACEMIND_",
        )
        return (
            init_settings,
            env_settings,
            legacy_env,
            dotenv_settings,
            legacy_dotenv,
            file_secret_settings,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
