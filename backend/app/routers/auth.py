"""Registro, acceso, perfil y baja."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import schemas
from app.clock import now_ts
from app.db import begin_write
from app.deps import Context, Ctx, CurrentUser, client_ip
from app.errors import ApiError
from app.models import User
from app.ratelimit import too_many_requests
from app.security import TOKEN_SECONDS, create_token, hash_password, verify_password
from app.services.account import delete_account

router = APIRouter()


def _user_out(user: User) -> schemas.UserOut:
    return schemas.UserOut(id=user.id, email=user.email, display_name=user.display_name)


def _auth_out(ctx: Ctx, user: User) -> schemas.AuthOut:
    token = create_token(ctx.settings.jwt_secret, user.id)
    return schemas.AuthOut(access_token=token, expires_in=TOKEN_SECONDS, user=_user_out(user))


def _bad_credentials() -> ApiError:
    return ApiError(401, "INVALID_CREDENTIALS", "Correo o contraseña incorrectos.")


@router.post("/auth/register", status_code=201)
def register(body: schemas.RegisterIn, ctx: Context, request: Request) -> schemas.AuthOut:
    """EMAIL_TAKEN sigue revelando qué correos existen (contrato); el límite por IP encarece el sondeo masivo."""
    limiter, ip = request.app.state.register_limiter, client_ip(request)
    wait = limiter.retry_after(ip)
    if wait:
        raise too_many_requests(wait)
    limiter.record(ip)
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        display_name=body.display_name,
        created_at=now_ts(),
    )
    begin_write(ctx.db)
    ctx.db.add(user)
    try:
        ctx.db.commit()
    except IntegrityError as exc:
        ctx.db.rollback()
        raise ApiError(409, "EMAIL_TAKEN", "Ese correo ya está registrado.") from exc
    return _auth_out(ctx, user)


@router.post("/auth/login")
def login(body: schemas.LoginIn, ctx: Context, request: Request) -> schemas.AuthOut:
    """Bloqueo temporal por correo y por IP tras varios fallos, exista o no la cuenta (no revela cuál)."""
    state = request.app.state
    email_key, ip_key = body.email, client_ip(request)
    wait = max(state.login_email_limiter.retry_after(email_key), state.login_ip_limiter.retry_after(ip_key))
    if wait:
        raise too_many_requests(wait)
    user = ctx.db.scalars(select(User).where(User.email == body.email)).first()
    if not verify_password(body.password, user.password_hash if user else None):
        state.login_email_limiter.record(email_key)
        state.login_ip_limiter.record(ip_key)
        raise _bad_credentials()
    state.login_email_limiter.reset(email_key)
    return _auth_out(ctx, user)


@router.get("/me")
def me(user: CurrentUser) -> schemas.UserOut:
    return _user_out(user)


@router.delete("/me", status_code=204)
def delete_me(body: schemas.DeleteAccountIn, ctx: Context, user: CurrentUser) -> Response:
    if not verify_password(body.password, user.password_hash):
        raise _bad_credentials()
    delete_account(ctx, user.id)
    return Response(status_code=204)
