"""Dependencias de FastAPI."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, File, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError
from app.models import User
from app.ratelimit import too_many_requests
from app.security import read_token
from app.storage import Storage

bearer = HTTPBearer(auto_error=False)


@dataclass(slots=True)
class Ctx:
    """Recursos de una petición."""

    db: Session
    settings: Settings
    storage: Storage


def get_ctx(request: Request) -> Iterator[Ctx]:
    state = request.app.state
    with state.sessions() as session:
        yield Ctx(session, state.settings, state.storage)


Context = Annotated[Ctx, Depends(get_ctx)]


def get_user(ctx: Context, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> User:
    if credentials is None:
        raise ApiError(401, "UNAUTHORIZED", "Necesitas iniciar sesión.")
    user = ctx.db.get(User, read_token(ctx.settings.jwt_secret, credentials.credentials))
    if user is None or user.anonymized_at is not None:
        raise ApiError(401, "UNAUTHORIZED", "Sesión no válida o caducada.")
    return user


CurrentUser = Annotated[User, Depends(get_user)]


def read_upload(ctx: Context, file: Annotated[UploadFile, File()]) -> bytes:
    """Lee como máximo el límite + 1 byte y responde 413 si se supera."""
    data = file.file.read(ctx.settings.max_upload_bytes + 1)
    if len(data) > ctx.settings.max_upload_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", f"El fichero supera {ctx.settings.max_upload_mb} MB.")
    return data


Upload = Annotated[bytes, Depends(read_upload)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def limit_public_verification(request: Request) -> None:
    """Límite por IP en la verificación pública: cada petición relee ficheros y recalcula hashes."""
    limiter = request.app.state.verify_limiter
    key = client_ip(request)
    wait = limiter.retry_after(key)
    if wait:
        raise too_many_requests(wait)
    limiter.record(key)
