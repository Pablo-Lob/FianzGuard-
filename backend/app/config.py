"""Configuración por variables de entorno FG_* (ver CLAUDE.md)."""

from __future__ import annotations

from pathlib import Path
from string import Formatter
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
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
    swh_enabled: bool = False
    swh_base_url: str = ""
    swh_api_key: SecretStr = SecretStr("")
    swh_webhook_secret: SecretStr = SecretStr("")
    swh_timeout_seconds: float = Field(default=15, gt=0)
    swh_total_timeout_seconds: float = Field(default=30, gt=0)
    swh_max_pdf_mb: int = Field(default=10, ge=1)
    swh_max_signed_pdf_mb: int = Field(default=25, ge=1)
    swh_min_poll_seconds: int = Field(default=15, ge=0)
    swh_sending_stale_minutes: int = Field(default=5, ge=1)
    swh_max_attempts: int = Field(default=5, ge=1)
    swh_user_max_per_hour: int = Field(default=10, ge=1)
    swh_consent_version: str = "1"
    swh_auth_header: str = "Authorization"
    swh_auth_scheme: str = "Bearer"
    swh_webhook_signature_header: str = "X-Signature"
    swh_create_path: str = ""
    swh_list_path: str = ""
    swh_status_path: str = ""
    swh_download_path: str = ""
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
        if self.swh_enabled:
            self._check_signing()
        return self

    def _check_signing(self) -> None:
        required = {
            "FG_SWH_BASE_URL": self.swh_base_url,
            "FG_SWH_API_KEY": self.swh_api_key.get_secret_value(),
            "FG_SWH_WEBHOOK_SECRET": self.swh_webhook_secret.get_secret_value(),
            "FG_SWH_CREATE_PATH": self.swh_create_path,
            "FG_SWH_LIST_PATH": self.swh_list_path,
            "FG_SWH_STATUS_PATH": self.swh_status_path,
            "FG_SWH_DOWNLOAD_PATH": self.swh_download_path,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ValueError(f"con FG_SWH_ENABLED=true faltan: {', '.join(missing)}")
        self._check_signing_urls()
        if not self.swh_consent_version.strip():
            raise ValueError("FG_SWH_CONSENT_VERSION no puede estar vacío con la integración activa")
        for path in (self.swh_status_path, self.swh_download_path):
            names = {name for _, name, _, _ in Formatter().parse(path) if name is not None}
            if names != {"token"}:
                raise ValueError("FG_SWH_STATUS_PATH y FG_SWH_DOWNLOAD_PATH deben usar solo {token}")
        if self.env == "prod":
            if urlsplit(self.swh_base_url).scheme != "https":
                raise ValueError("en prod FG_SWH_BASE_URL debe ser https")
            if len(self.swh_webhook_secret.get_secret_value()) < MIN_SECRET_LENGTH:
                raise ValueError(f"en prod FG_SWH_WEBHOOK_SECRET es obligatorio ({MIN_SECRET_LENGTH}+ caracteres)")

    def _check_signing_urls(self) -> None:
        base = urlsplit(self.swh_base_url)
        local = base.hostname in ("localhost", "127.0.0.1", "::1")
        if base.scheme not in ("https", "http") or not base.hostname or (base.scheme == "http" and not local):
            raise ValueError("FG_SWH_BASE_URL debe ser una URL https con host (http solo para localhost)")
        if base.username or base.password or base.query or base.fragment:
            raise ValueError("FG_SWH_BASE_URL no puede llevar usuario, contraseña, query ni fragmento")
        paths = (self.swh_create_path, self.swh_list_path, self.swh_status_path, self.swh_download_path)
        if any(not path.startswith("/") or path.startswith("//") for path in paths):
            raise ValueError("las rutas FG_SWH_*_PATH deben empezar por una sola /")

    @property
    def cors_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def swh_max_pdf_bytes(self) -> int:
        return self.swh_max_pdf_mb * 1024 * 1024
