"""Aplicación FastAPI de FianzaGuard."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.errors import ApiError
from app.middleware import BodyLimitMiddleware
from app.ratelimit import SlidingWindowLimiter
from app.routers import auth, external_signing, files, inspections, properties, public
from app.services.signing import HttpSigningProvider, SigningProvider
from app.storage import LocalStorage

logger = logging.getLogger(__name__)

MULTIPART_MARGIN = 1024 * 1024
HTTP_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "FILE_TOO_LARGE"}


def _error(
    status: int, code: str, message: str, fields: list[dict] | None = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, "fields": fields}, status_code=status, headers=headers)


async def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
    return _error(exc.status, exc.code, exc.message, exc.fields, exc.headers)


async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # nunca se devuelve el valor recibido: puede contener la contraseña
    fields = [
        {"field": ".".join(str(part) for part in error["loc"][1:]) or str(error["loc"][0]), "message": error["msg"]}
        for error in exc.errors()
    ]
    return _error(422, "VALIDATION_ERROR", "Datos no válidos.", fields)


async def _http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    return _error(exc.status_code, HTTP_CODES.get(exc.status_code, "BAD_REQUEST"), "Petición no válida.")


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Error no controlado en %s %s", request.method, request.url.path, exc_info=exc)
    return _error(500, "INTERNAL_ERROR", "Error interno.")


def _security_headers(settings: Settings):
    async def middleware(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if settings.env == "prod":
            # solo en producción: el navegador la ignora por HTTP y en local fijaría HTTPS para localhost
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    return middleware


def create_app(settings: Settings | None = None, signing_provider: SigningProvider | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_url)
        init_db(engine)
        app.state.sessions = make_session_factory(engine)
        app.state.storage = LocalStorage(settings.storage_dir)
        if getattr(app.state, "signing_provider", None) is None and settings.swh_enabled:
            app.state.signing_provider = HttpSigningProvider(settings)
        app.state.templates = json.loads((settings.shared_dir / "templates.json").read_text(encoding="utf-8"))
        yield
        provider = getattr(app.state, "signing_provider", None)
        if isinstance(provider, HttpSigningProvider):
            provider.close()
        engine.dispose()

    app = FastAPI(title="FianzaGuard", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.signing_provider = signing_provider
    lockout = settings.login_lockout_seconds
    app.state.login_email_limiter = SlidingWindowLimiter(settings.login_max_failures, lockout)
    app.state.login_ip_limiter = SlidingWindowLimiter(settings.login_ip_max_failures, lockout)
    app.state.register_limiter = SlidingWindowLimiter(settings.register_max_per_hour, 3600)
    app.state.signing_limiter = SlidingWindowLimiter(settings.swh_user_max_per_hour, 3600)
    app.state.verify_limiter = SlidingWindowLimiter(settings.verify_max_per_minute, 60)
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_upload_bytes + MULTIPART_MARGIN)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_list,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )
    app.middleware("http")(_security_headers(settings))
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
    for module in (public, auth, properties, inspections, files, external_signing):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
