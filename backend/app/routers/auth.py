"""Registro, acceso, perfil y baja."""

from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import schemas
from app.clock import now_ts
from app.db import begin_write
from app.deps import Context, Ctx, CurrentUser
from app.errors import ApiError
from app.models import User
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
def register(body: schemas.RegisterIn, ctx: Context) -> schemas.AuthOut:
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
def login(body: schemas.LoginIn, ctx: Context) -> schemas.AuthOut:
    user = ctx.db.scalars(select(User).where(User.email == body.email)).first()
    if not verify_password(body.password, user.password_hash if user else None):
        raise _bad_credentials()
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
