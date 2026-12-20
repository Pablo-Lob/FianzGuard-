from __future__ import annotations

import time

import jwt
import pytest
from pydantic import ValidationError

from app.config import Settings

from .conftest import PASSWORD, Actor


def test_register_login_me(client):
    actor = Actor(client, "Ana@Test.example", "Ana")
    login = client.post("/api/auth/login", json={"email": "ana@test.example", "password": PASSWORD})
    assert login.status_code == 200
    assert login.json()["expires_in"] == 3600
    assert actor.get("/api/me").json() == {"id": actor.user_id, "email": "ana@test.example", "display_name": "Ana"}


def test_duplicate_email_is_409(client):
    Actor(client, "ana@test.example", "Ana")
    body = {"email": "ANA@test.example", "password": PASSWORD, "display_name": "Otra"}
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 409
    assert response.json()["code"] == "EMAIL_TAKEN"


@pytest.mark.parametrize("email", ["ana@test.example", "nadie@test.example"])
def test_wrong_credentials(client, email):
    Actor(client, "ana@test.example", "Ana")
    response = client.post("/api/auth/login", json={"email": email, "password": "incorrecta-123"})
    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_CREDENTIALS"


def test_validation_error_format_does_not_echo_password(client):
    response = client.post("/api/auth/register", json={"email": "mal", "password": "corta", "display_name": "  "})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert {field["field"] for field in body["fields"]} == {"email", "password", "display_name"}
    assert "corta" not in response.text


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer basura"}])
def test_missing_or_bad_token(client, header):
    response = client.get("/api/me", headers=header)
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


def test_expired_and_unsigned_tokens(client, settings):
    actor = Actor(client, "ana@test.example", "Ana")
    expired = jwt.encode({"sub": actor.user_id, "exp": int(time.time()) - 5}, settings.jwt_secret, algorithm="HS256")
    unsigned = jwt.encode({"sub": actor.user_id, "exp": int(time.time()) + 60}, None, algorithm="none")
    for token in (expired, unsigned):
        assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_password_is_stored_with_argon2id(client, app):
    Actor(client, "ana@test.example", "Ana")
    with app.state.sessions() as session:
        stored = session.connection().exec_driver_sql("SELECT password_hash FROM users").scalar_one()
    assert stored.startswith("$argon2id$")


def test_health_templates_openapi_and_unknown_route(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    templates = client.get("/api/templates").json()
    assert templates["version"] == 1
    shared_flat = next(t for t in templates["templates"] if t["key"] == "piso_compartido_4")
    assert shared_flat["rooms"].count("dormitorio") == 4
    assert client.get("/docs").status_code == 200
    missing = client.get("/api/no-existe")
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"


def test_cors_is_restricted(client):
    preflight = {"Access-Control-Request-Method": "GET"}
    allowed = client.options("/api/me", headers={"Origin": "http://localhost:5173", **preflight})
    denied = client.options("/api/me", headers={"Origin": "https://malo.example", **preflight})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers


def test_prod_rejects_development_secrets():
    secret, dev = "x" * 40, "dev-only-" + "x" * 40
    for name in ("jwt_secret", "seal_key", "url_signing_key"):
        secrets = {"jwt_secret": secret, "seal_key": secret, "url_signing_key": secret, name: dev}
        with pytest.raises(ValueError, match="obligatorio"):
            Settings(env="prod", **secrets)


def test_prod_requires_secrets_and_no_wildcard_cors(monkeypatch):
    for name in ("FG_JWT_SECRET", "FG_SEAL_KEY", "FG_URL_SIGNING_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValidationError):
        Settings(env="prod")
    with pytest.raises(ValidationError):
        Settings(env="test", cors_origins="*")
    secret = "x" * 40
    assert Settings(env="prod", jwt_secret=secret, seal_key=secret, url_signing_key=secret).env == "prod"
