from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env", extra="ignore"
    )
    app_env: Literal["development", "test", "production"] = "development"
    storage_backend: Literal["memory", "aws"] = "memory"
    table_name: str | None = None
    monitor_daily: bool = False
    bucket_name: str | None = None
    jwt_issuer: str | None = None
    jwt_client: str | None = None
    cors_origins: list[str] | None = None

    @property
    def allowed_origins(self) -> list[str]:
        if self.cors_origins is not None:
            return self.cors_origins
        if self.app_env == "development":
            return ["http://localhost:5173", "http://127.0.0.1:5173"]
        return []
