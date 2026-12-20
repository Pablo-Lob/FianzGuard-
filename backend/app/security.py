"""Argon2id, JWT HS256 y URLs firmadas (ADR-0008)."""

from __future__ import annotations

import hashlib
import hmac
import time

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.errors import ApiError, not_found

TOKEN_SECONDS = 3600
URL_SECONDS = 600
_hasher = PasswordHash((Argon2Hasher(),))
_DUMMY_HASH = _hasher.hash("hash-ficticio-para-igualar-tiempos")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored: str | None) -> bool:
    """Siempre ejecuta Argon2, exista o no el usuario."""
    matches = _hasher.verify(password, stored or _DUMMY_HASH)
    return bool(stored) and matches


def create_token(secret: str, user_id: str) -> str:
    now = int(time.time())
    return jwt.encode({"sub": user_id, "iat": now, "exp": now + TOKEN_SECONDS}, secret, algorithm="HS256")


def read_token(secret: str, token: str) -> str:
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError as exc:
        raise ApiError(401, "UNAUTHORIZED", "Sesión no válida o caducada.") from exc
    return claims["sub"]


def _signature(key: str, path: str, exp: int) -> str:
    return hmac.new(key.encode(), f"{path}|{exp}".encode(), hashlib.sha256).hexdigest()


def sign_url(key: str, path: str, **params: str) -> str:
    exp = int(time.time()) + URL_SECONDS
    extra = "".join(f"{name}={value}&" for name, value in params.items())
    return f"{path}?{extra}exp={exp}&sig={_signature(key, path, exp)}"


def check_url(key: str, path: str, exp: str, sig: str) -> None:
    """Sin firma válida y vigente se responde 404, como si no existiera."""
    well_formed = exp.isascii() and exp.isdigit() and len(exp) <= 12 and sig.isascii()
    if not well_formed or int(exp) < time.time() or not hmac.compare_digest(_signature(key, path, int(exp)), sig):
        raise not_found()
