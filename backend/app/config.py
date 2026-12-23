"""Configuración por variables de entorno FG_* (ver CLAUDE.md)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
SECRET_FIELDS = ("jwt_secret", "seal_key", "url_signing_key")
MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FG_")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "sqlite:///./data/fianzaguard.db"
    jwt_secret: str = "dev-only-jwt-secret-no-usar-en-produccion"  # noqa: S105
    seal_key: str = "dev-only-seal-key-no-usar-en-produccion"
    url_signing_key: str = "dev-only-url-key-no-usar-en-produccion"
    storage_dir: Path = Path("./data/uploads")
    cors_origins: str = "http://localhost:5173,http://localhost:4173"
    public_base_url: str = "http://localhost:5173"
    max_upload_mb: int = Field(default=10, ge=1, le=50)
    shared_dir: Path = REPO_ROOT / "shared"
    login_max_failures: int = Field(default=5, ge=1)
    login_ip_max_failures: int = Field(default=30, ge=1)
    login_lockout_seconds: int = Field(default=900, ge=1)
    register_max_per_hour: int = Field(default=20, ge=1)
    verify_max_per_minute: int = Field(default=60, ge=1)

    @model_validator(mode="after")
    def _check_secrets(self) -> Settings:
        if "*" in self.cors_list:
            raise ValueError("FG_CORS_ORIGINS no admite '*'")
        if self.env == "prod":
            for name in SECRET_FIELDS:
                value = getattr(self, name)
                weak = len(value) < MIN_SECRET_LENGTH or value.startswith("dev-only-")
                if name not in self.model_fields_set or weak:
                    raise ValueError(f"en prod FG_{name.upper()} es obligatorio ({MIN_SECRET_LENGTH}+ caracteres)")
        return self

    @property
    def cors_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024
