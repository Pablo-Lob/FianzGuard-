from __future__ import annotations

import hashlib
import hmac
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.clock import now_ts
from app.config import Settings
from app.domain.seal import signed_mac
from app.main import create_app
from app.models import SignatureRequest
from app.services.signing import FakeSigningProvider, HttpSigningProvider, Signer, SigningError

from .conftest import Flat

WEBHOOK_SECRET = "secreto-de-prueba-del-aviso-0123456789"
SIGNING = {
    "swh_enabled": True,
    "swh_base_url": "https://firma.test.example",
    "swh_api_key": "clave-de-prueba-no-real-1234",
    "swh_webhook_secret": WEBHOOK_SECRET,
    "swh_create_path": "/crear",
    "swh_list_path": "/listar",
    "swh_status_path": "/estado/{token}",
    "swh_download_path": "/pdf/{token}",
}


@pytest.fixture
def fake() -> FakeSigningProvider:
    return FakeSigningProvider()


@pytest.fixture
def signing_client(tmp_path, fake):
    settings = Settings(
        env="test",
        database_url=f"sqlite:///{(tmp_path / 'sig.db').as_posix()}",
        storage_dir=tmp_path / "uploads",
        swh_min_poll_seconds=0,
        **SIGNING,
    )
    app = create_app(settings, signing_provider=fake)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def sealed(signing_client):
    flat = Flat(signing_client)
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]
    assert flat.set_element(inspection["id"], element["id"]).status_code == 200
    assert flat.upload(inspection["id"], element["id"]).status_code == 201
    flat.sign_both(inspection["id"])
    response = flat.tenant.post(f"/api/inspections/{inspection['id']}/close")
    assert response.status_code == 200, response.text
    return flat, inspection["id"], response.json()


CONSENT = {"consent_version": "1", "others_informed": True}


def send(flat, inspection_id, body=None):
    return flat.tenant.post(f"/api/inspections/{inspection_id}/external-signature", json=body or CONSENT)


def webhook(client, token, secret=WEBHOOK_SECRET, header="X-Signature"):
    body = json.dumps({"token": token}).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/api/webhooks/signing", content=body, headers={header: signature})


def test_disabled_integration_is_not_found(client, flat):
    inspection = flat.inspection()
    response = flat.tenant.post(f"/api/inspections/{inspection['id']}/external-signature", json=CONSENT)
    assert response.status_code == 404
    assert client.post("/api/webhooks/signing", content=b"{}").status_code == 404
    assert flat.tenant.post(f"/api/inspections/{inspection['id']}/close").status_code == 409


@pytest.mark.parametrize(
    "body", [{"consent_version": "0", "others_informed": True}, {"consent_version": "1", "others_informed": False}]
)
def test_nothing_is_sent_without_valid_consent(sealed, fake, body):
    flat, inspection_id, _ = sealed
    response = send(flat, inspection_id, body)
    assert response.status_code == 422
    assert response.json()["code"] == "CONSENT_REQUIRED"
    assert fake.calls == []


def test_send_signs_sealed_pdf_in_order_and_records_consent(sealed, fake, signing_client):
    flat, inspection_id, seal = sealed
    response = send(flat, inspection_id)
    assert response.status_code == 202
    body = response.json()
    assert (body["status"], body["consent_version"], body["attempts"]) == ("PENDIENTE_FIRMA", "1", 1)
    assert body["consent_at"]
    sent = next(iter(fake.requests.values()))
    assert hashlib.sha256(sent["pdf"]).hexdigest() == seal["pdf_sha256"]
    assert sent["signers"] == [Signer("Lucía", "lucia@test.example"), Signer("Andrés", "andres@test.example")]
    assert send(flat, inspection_id).status_code == 409


def test_status_polls_and_stores_signed_pdf(sealed, fake, signing_client):
    flat, inspection_id, seal = sealed
    send(flat, inspection_id)
    url = f"/api/inspections/{inspection_id}/external-signature"
    assert flat.tenant.get(url).json()["status"] == "PENDIENTE_FIRMA"
    fake.set_state("fake-1", "SIGNED")
    done = flat.landlord.get(url).json()
    assert done["status"] == "FIRMADA"
    assert done["signed_pdf_sha256"] and done["signed_at"]
    pdf = signing_client.get(done["signed_pdf_url"])
    assert pdf.status_code == 200 and hashlib.sha256(pdf.content).hexdigest() == done["signed_pdf_sha256"]
    with signing_client.app.state.sessions() as db:
        stored = db.query(SignatureRequest).one()
        expected = signed_mac(
            signing_client.app.state.settings.seal_key,
            seal["root_hash"],
            seal["pdf_sha256"],
            done["signed_pdf_sha256"],
            "fake-1",
        )
        assert stored.signed_mac == expected
    verify = signing_client.get(f"/api/public/verify/{inspection_id}", params={"r": seal["root_hash"]}).json()
    assert verify["result"] == "INTEGRO"


@pytest.mark.parametrize(("remote", "expected"), [("REJECTED", "RECHAZADA"), ("EXPIRED", "EXPIRADA")])
def test_rejected_or_expired_can_be_sent_again(sealed, fake, remote, expected):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    fake.set_state("fake-1", remote)
    url = f"/api/inspections/{inspection_id}/external-signature"
    assert flat.tenant.get(url).json()["status"] == expected
    assert send(flat, inspection_id).json()["attempts"] == 2
    assert len(fake.requests) == 2  # una solicitud nueva: la antigua sigue rechazada o caducada
    assert flat.tenant.get(url).json()["status"] == "PENDIENTE_FIRMA"


def test_failure_is_recorded_and_retry_reconciles_without_duplicating(sealed, fake):
    flat, inspection_id, _ = sealed
    fake.lose_next_create_response = True
    response = send(flat, inspection_id)
    assert response.status_code == 502
    assert response.json()["code"] == "SIGNING_UNAVAILABLE"
    state = flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature").json()
    assert (state["status"], state["attempts"]) == ("FALLIDA", 1)
    assert "respuesta perdida" in state["last_error"]
    assert send(flat, inspection_id).status_code == 202
    assert len(fake.requests) == 1  # se encontró la existente, no se creó otra


def test_provider_down_on_status_keeps_last_known_state(sealed, fake):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    fake.fail_next.append(SigningError("caído", retryable=True))
    response = flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature")
    assert response.status_code == 200
    assert response.json()["status"] == "PENDIENTE_FIRMA"


def test_unsealed_inspection_and_outsiders(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    draft = flat.inspection("SALIDA")
    assert send(flat, draft["id"]).status_code == 409
    from .conftest import Actor

    stranger = Actor(signing_client, "otra@test.example", "Otra")
    response = stranger.post(f"/api/inspections/{inspection_id}/external-signature", json=CONSENT)
    assert response.status_code == 404


def test_webhook_requires_valid_signature(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    assert signing_client.post("/api/webhooks/signing", content=b'{"token":"fake-1"}').status_code == 401
    assert webhook(signing_client, "fake-1", secret="otro-secreto-distinto-de-32-caracteres!").status_code == 401
    fake.set_state("fake-1", "SIGNED")
    assert webhook(signing_client, "fake-1").status_code == 204
    assert webhook(signing_client, "fake-1").status_code == 204  # duplicado: no cambia nada
    assert webhook(signing_client, "desconocido").status_code == 204
    state = flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature").json()
    assert state["status"] == "FIRMADA"
    assert fake.calls.count("download") == 1


def test_webhook_does_not_trust_its_payload(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    body = json.dumps({"token": "fake-1", "status": "signed"}).encode()
    signature = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    signing_client.post("/api/webhooks/signing", content=body, headers={"X-Signature": f"sha256={signature}"})
    assert flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature").json()["status"] == "PENDIENTE_FIRMA"


def test_account_deletion_removes_signed_pdf(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    fake.set_state("fake-1", "SIGNED")
    flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature")
    assert flat.tenant.delete("/api/me", json={"password": "Contrasena-Segura-1"}).status_code == 204
    with signing_client.app.state.sessions() as db:
        assert db.query(SignatureRequest).one().signed_pdf_key is None


def test_signed_mac_changes_with_every_input():
    h = lambda c: c * 64  # noqa: E731
    base = signed_mac("clave", h("a"), h("b"), h("c"), "t")
    assert base == signed_mac("clave", h("a"), h("b"), h("c"), "t")
    assert (
        len(
            {
                base,
                signed_mac("otra", h("a"), h("b"), h("c"), "t"),
                signed_mac("clave", h("d"), h("b"), h("c"), "t"),
                signed_mac("clave", h("a"), h("d"), h("c"), "t"),
                signed_mac("clave", h("a"), h("b"), h("d"), "t"),
                signed_mac("clave", h("a"), h("b"), h("c"), "u"),
            }
        )
        == 6
    )


def test_config_requires_everything_when_enabled_and_hides_secrets(tmp_path):
    with pytest.raises(ValidationError, match="FG_SWH_API_KEY"):
        Settings(env="test", swh_enabled=True, swh_base_url="https://x.example")
    settings = Settings(env="test", **SIGNING)
    assert "clave-de-prueba" not in repr(settings) and WEBHOOK_SECRET not in repr(settings)
    Settings(env="test")  # apagada: no exige nada


def test_prod_enabled_requires_https_and_long_webhook_secret():
    strong = "x" * 40
    base = {"env": "prod", "jwt_secret": strong, "seal_key": strong + "1", "url_signing_key": strong + "2", **SIGNING}
    with pytest.raises(ValidationError, match="https"):
        Settings(**{**base, "swh_base_url": "http://firma.test.example"})
    with pytest.raises(ValidationError, match="WEBHOOK_SECRET"):
        Settings(**{**base, "swh_webhook_secret": "corto"})
    Settings(**{**base, "swh_webhook_secret": strong})


def _http(handler):
    settings = Settings(env="test", **SIGNING)
    return HttpSigningProvider(settings, transport=httpx.MockTransport(handler)), settings


def test_http_provider_sends_bearer_key_and_payload():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"status": "success", "token": "abc-123"})

    provider, _ = _http(handler)
    remote = provider.create("FG-1", "Informe", b"%PDF-1", [Signer("A", "a@x.example"), Signer("B", "b@x.example")])
    assert remote.token == "abc-123"
    assert seen["auth"] == "Bearer clave-de-prueba-no-real-1234"
    assert seen["body"]["signing_order"] == "sequential" and seen["body"]["verification_channel"] == "email"
    assert "[FG-1]" in seen["body"]["title"]
    assert [s["email"] for s in seen["body"]["signers"]] == ["a@x.example", "b@x.example"]


def test_http_provider_find_get_and_download():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/listar":
            return httpx.Response(
                200, json={"contracts": [{"token": "tok-001", "title": "Informe [FG-9]", "status": "pending"}]}
            )
        if request.url.path == "/estado/tok-001":
            return httpx.Response(200, json={"contract": {"status": "signed"}})
        return httpx.Response(200, content=b"%PDF-1 firmado")

    provider, _ = _http(handler)
    assert provider.find("FG-9").token == "tok-001"
    assert provider.find("FG-10") is None
    assert provider.get("tok-001").state == "SIGNED"
    assert provider.download_signed("tok-001").startswith(b"%PDF-")


@pytest.mark.parametrize(("status", "retryable"), [(500, True), (429, True), (401, False), (400, False)])
def test_http_provider_maps_errors(status, retryable):
    provider, _ = _http(lambda request: httpx.Response(status, json={"message": "clave-de-prueba-no-real-1234"}))
    with pytest.raises(SigningError) as caught:
        provider.get("tok-001")
    assert caught.value.retryable is retryable
    assert "clave-de-prueba" not in str(caught.value)


def test_http_provider_timeout_and_garbage_responses():
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("https://firma.test.example/estado/t clave-de-prueba-no-real-1234")

    provider, _ = _http(boom)
    with pytest.raises(SigningError) as caught:
        provider.get("tok-001")
    assert caught.value.retryable and "clave-de-prueba" not in str(caught.value)

    provider, _ = _http(lambda request: httpx.Response(200, content=b"no es json"))
    with pytest.raises(SigningError, match="no válida"):
        provider.get("tok-001")
    provider, _ = _http(lambda request: httpx.Response(200, json={"status": "success"}))
    with pytest.raises(SigningError, match="identificador"):
        provider.create("FG-1", "x", b"%PDF-", [])
    provider, _ = _http(lambda request: httpx.Response(200, content=b"<html>"))
    with pytest.raises(SigningError, match="PDF"):
        provider.download_signed("tok-001")


def test_oversized_pdf_is_rejected_before_sending(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    signing_client.app.state.settings.swh_max_pdf_mb = 0
    response = send(flat, inspection_id)
    assert response.status_code == 413
    assert fake.calls == []


def test_closing_always_requires_both_internal_signatures(signing_client):
    flat = Flat(signing_client)
    inspection = flat.inspection()
    closing = f"/api/inspections/{inspection['id']}/close"
    assert flat.tenant.post(closing).status_code == 409
    assert flat.tenant.post(closing + "?without_internal_signatures=true").status_code == 409


def test_non_retryable_failure_while_pending_marks_request_failed(sealed, fake):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    fake.fail_next.append(SigningError("respuesta no válida", retryable=False))
    state = flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature").json()
    assert state["status"] == "FALLIDA" and "no válida" in state["last_error"]
    assert send(flat, inspection_id).status_code == 202


def test_unknown_remote_status_is_never_taken_as_signed():
    provider, _ = _http(
        lambda request: httpx.Response(200, json={"contract": {"status": "in_progress", "signed_at": "x"}})
    )
    assert provider.get("tok-001").state == "PENDING"


def test_config_rejects_path_templates_with_other_placeholders():
    with pytest.raises(ValidationError, match="token"):
        Settings(env="test", **{**SIGNING, "swh_status_path": "/estado/{id}/{token}"})


def test_httpx_is_a_production_dependency():
    import tomllib
    from pathlib import Path

    project = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert any(dep.startswith("httpx") for dep in project["dependencies"])
    assert not any(dep.startswith("httpx") for dep in project["optional-dependencies"]["dev"])


def test_app_starts_without_development_extras():
    import subprocess
    import sys
    from pathlib import Path

    code = (
        "import sys\n"
        "class Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in {'pytest', 'hypothesis', 'pypdf', 'ruff'}:\n"
        "            raise ImportError(name)\n"
        "sys.meta_path.insert(0, Block())\n"
        "from app.config import Settings\n"
        "from app.main import create_app\n"
        "from app.services.signing import HttpSigningProvider\n"
        "create_app(Settings(env='test'))\n"
    )
    result = subprocess.run(  # noqa: S603  (código fijo de la prueba)
        [sys.executable, "-c", code], cwd=Path(__file__).parents[2], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr[-500:]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("swh_base_url", "http://firma.test.example"),
        ("swh_base_url", "https://usuario:clave@firma.test.example"),
        ("swh_base_url", "https://firma.test.example/?a=1"),
        ("swh_base_url", "https:///sin-host"),
        ("swh_create_path", "crear"),
        ("swh_list_path", "//otro.example/listar"),
        ("swh_consent_version", "  "),
    ],
)
def test_config_rejects_unsafe_urls_paths_and_empty_consent(field, value):
    with pytest.raises(ValidationError):
        Settings(env="test", **{**SIGNING, field: value})


def test_http_is_allowed_for_localhost_only():
    Settings(env="test", **{**SIGNING, "swh_base_url": "http://localhost:9000"})


@pytest.mark.parametrize("token", ["../x", "a b c d e f", "x" * 121, "abc", "abc/def/ghi"])
def test_provider_rejects_malformed_tokens(token):
    provider, _ = _http(lambda request: httpx.Response(200, json={"status": "success", "token": token}))
    with pytest.raises(SigningError):
        provider.create("FG-1", "x", b"%PDF-", [])
    with pytest.raises(SigningError):
        provider.get(token)
    with pytest.raises(SigningError):
        provider.download_signed(token)


def test_provider_sends_identity_encoding_and_caps_response_size():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["encoding"] = request.headers["Accept-Encoding"]
        return httpx.Response(200, content=b"x" * (2 * 1024 * 1024))

    provider, _ = _http(handler)
    with pytest.raises(SigningError, match="demasiado grande") as caught:
        provider.get("tok-001")
    assert seen["encoding"] == "identity" and not caught.value.retryable


def test_provider_caps_signed_pdf_size():
    provider, settings = _http(lambda request: httpx.Response(200, content=b"%PDF-" + b"0" * (2 * 1024 * 1024)))
    settings.swh_max_signed_pdf_mb = 1
    with pytest.raises(SigningError, match="demasiado grande"):
        provider.download_signed("tok-001")


def test_provider_enforces_total_deadline(monkeypatch):
    provider, settings = _http(lambda request: httpx.Response(200, content=b"%PDF-" + b"0" * 10))
    clock = iter([0.0, 100.0, 200.0, 300.0])
    monkeypatch.setattr("app.services.signing.http.time.monotonic", lambda: next(clock))
    with pytest.raises(SigningError, match="tardó demasiado") as caught:
        provider.download_signed("tok-001")
    assert caught.value.retryable
    assert settings.swh_total_timeout_seconds == 30


def test_find_fails_closed_when_the_list_is_paginated():
    body = {"contracts": [{"token": "tok-001", "title": "otro"}], "next_page": 2}
    provider, _ = _http(lambda request: httpx.Response(200, json=body))
    with pytest.raises(SigningError, match="paginada") as caught:
        provider.find("FG-9-1")
    assert not caught.value.retryable
    body["contracts"].append({"token": "tok-002", "title": "Informe [FG-9-1]"})
    assert provider.find("FG-9-1").token == "tok-002"


def _set(client, **changes):
    for name, value in changes.items():
        setattr(client.app.state.settings, name, value)


def test_status_does_not_query_the_engine_more_than_once_per_interval(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    _set(signing_client, swh_min_poll_seconds=60)
    url = f"/api/inspections/{inspection_id}/external-signature"
    for _ in range(3):
        assert flat.tenant.get(url).json()["status"] == "PENDIENTE_FIRMA"
    assert fake.calls.count("get") == 1
    fake.set_state("fake-1", "SIGNED")
    assert webhook(signing_client, "fake-1").status_code == 204  # el aviso firmado sí consulta
    assert flat.tenant.get(url).json()["status"] == "FIRMADA"


def test_sending_is_limited_per_user_and_per_report(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    signing_client.app.state.signing_limiter.limit = 1
    assert send(flat, inspection_id).status_code == 202
    blocked = send(flat, inspection_id)
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0


def test_attempts_per_report_are_capped(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    _set(signing_client, swh_max_attempts=1)
    fake.fail_next.append(SigningError("caído", retryable=True))
    assert send(flat, inspection_id).status_code == 502
    again = send(flat, inspection_id)
    assert again.status_code == 409 and "máximo" in again.json()["message"]


def _with_request(client, **changes):
    with client.app.state.sessions() as db:
        row = db.query(SignatureRequest).one()
        for name, value in changes.items():
            setattr(row, name, value)
        db.commit()


def test_a_fresh_sending_state_blocks_a_second_send_until_it_goes_stale(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    fake.fail_next.append(SigningError("caído", retryable=True))
    assert send(flat, inspection_id).status_code == 502
    _with_request(signing_client, status="ENVIANDO", updated_at=now_ts())
    assert send(flat, inspection_id).status_code == 409
    _with_request(signing_client, updated_at="2020-01-01T00:00:00.000Z")
    assert send(flat, inspection_id).status_code == 202


def test_simultaneous_sends_create_one_request(sealed, fake):
    from concurrent.futures import ThreadPoolExecutor

    flat, inspection_id, _ = sealed
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: send(flat, inspection_id), range(2)))
    assert codes == [202, 409]
    assert len(fake.requests) == 1


def test_account_deletion_cancels_pending_requests(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    assert flat.landlord.delete("/api/me", json={"password": "Contrasena-Segura-1"}).status_code == 204
    with signing_client.app.state.sessions() as db:
        row = db.query(SignatureRequest).one()
        assert (row.status, row.external_token) == ("CANCELADA", None)
    fake.set_state("fake-1", "SIGNED")
    assert webhook(signing_client, "fake-1").status_code == 204  # ya no hay solicitud que seguir
    assert fake.calls.count("download") == 0
    assert send(flat, inspection_id).status_code == 409


def test_signed_pdf_is_not_stored_if_a_party_left_meanwhile(sealed, fake, signing_client):
    from app.models import User

    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    with signing_client.app.state.sessions() as db:
        db.get(User, flat.tenant.user_id).anonymized_at = now_ts()
        db.commit()
    fake.set_state("fake-1", "SIGNED")
    assert webhook(signing_client, "fake-1").status_code == 204
    with signing_client.app.state.sessions() as db:
        row = db.query(SignatureRequest).one()
        assert (row.status, row.signed_pdf_key, row.external_token) == ("CANCELADA", None, None)


def test_signed_pdf_must_carry_the_sealed_root(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    fake.set_state("fake-1", "SIGNED")
    fake.signed_override = b"%PDF-1.7 otro documento"
    state = flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature").json()
    assert state["status"] == "FALLIDA" and state["signed_pdf_url"] is None
    with signing_client.app.state.sessions() as db:
        assert db.query(SignatureRequest).one().signed_pdf_key is None


def test_consent_history_is_append_only(sealed, fake, signing_client):
    from sqlalchemy.exc import DBAPIError

    from app.models import SignatureConsent

    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    fake.set_state("fake-1", "REJECTED")
    flat.tenant.get(f"/api/inspections/{inspection_id}/external-signature")
    send(flat, inspection_id)
    with signing_client.app.state.sessions() as db:
        rows = db.query(SignatureConsent).all()
        assert len(rows) == 2 and {row.version for row in rows} == {"1"}
        rows[0].version = "9"
        with pytest.raises(DBAPIError):
            db.commit()
        db.rollback()
        db.delete(db.query(SignatureConsent).first())
        with pytest.raises(DBAPIError):
            db.commit()


def test_webhook_rejects_oversized_bodies_and_logs_why(sealed, signing_client, caplog):
    flat, inspection_id, _ = sealed
    big = b"x" * (70 * 1024)
    caplog.set_level("WARNING")
    declared = signing_client.post("/api/webhooks/signing", content=big, headers={"X-Signature": "00"})
    assert declared.status_code == 413
    streamed = signing_client.post(
        "/api/webhooks/signing", content=(big[i : i + 4096] for i in range(0, len(big), 4096))
    )
    assert streamed.status_code == 413
    assert signing_client.post("/api/webhooks/signing", content=b"{}").status_code == 401
    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "demasiado grande" in messages and "falta la firma" in messages and "testclient" in messages


def test_send_log_has_ids_but_no_personal_data(sealed, fake, caplog):
    flat, inspection_id, _ = sealed
    caplog.set_level("INFO")
    send(flat, inspection_id)
    text = " ".join(record.getMessage() for record in caplog.records)
    assert inspection_id in text and flat.tenant.user_id in text
    assert "@" not in text and "Lucía" not in text


def test_find_does_not_treat_a_single_complete_page_as_paginated():
    provider, _ = _http(lambda request: httpx.Response(200, json={"contracts": [], "page": 1, "pages": 1}))
    assert provider.find("FG-9-1") is None
    provider, _ = _http(lambda request: httpx.Response(200, json={"contracts": [], "page": 1, "pages": 3}))
    with pytest.raises(SigningError, match="paginada"):
        provider.find("FG-9-1")


def test_a_failure_does_not_overwrite_a_cancelled_request(sealed, fake, signing_client):
    flat, inspection_id, _ = sealed
    original_create = fake.create

    def create_then_cancel(*args, **kwargs):
        _with_request(signing_client, status="CANCELADA", external_token=None)
        original_create(*args, **kwargs)
        raise SigningError("agotado el tiempo", retryable=True)

    fake.create = create_then_cancel
    assert send(flat, inspection_id).status_code == 502
    with signing_client.app.state.sessions() as db:
        assert db.query(SignatureRequest).one().status == "CANCELADA"


def test_signed_pdf_is_not_stored_if_the_other_party_left(sealed, fake, signing_client):
    from app.models import User

    flat, inspection_id, _ = sealed
    send(flat, inspection_id)
    with signing_client.app.state.sessions() as db:
        db.get(User, flat.landlord.user_id).anonymized_at = now_ts()  # no es quien envió
        db.commit()
    fake.set_state("fake-1", "SIGNED")
    assert webhook(signing_client, "fake-1").status_code == 204
    with signing_client.app.state.sessions() as db:
        row = db.query(SignatureRequest).one()
        assert (row.status, row.signed_pdf_key) == ("CANCELADA", None)
