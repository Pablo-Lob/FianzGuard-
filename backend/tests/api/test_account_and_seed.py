from __future__ import annotations

import base64
import io
import json

import pytest
from pypdf import PdfReader

from app import seed

from .conftest import PASSWORD, image_bytes


def _text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def test_delete_account_needs_password(flat):
    response = flat.tenant.delete("/api/me", json={"password": "incorrecta-123"})
    assert response.status_code == 401


def test_delete_account_anonymizes_sealed_and_removes_drafts(flat, client, app):
    detail, seal, _ = flat.sealed_entry()
    exit_ = flat.inspection("SALIDA")
    element = exit_["rooms"][0]["elements"][0]["id"]
    assert flat.upload(exit_["id"], element).status_code == 201
    old_pdf = client.get(detail["report_url"]).content

    assert flat.tenant.delete("/api/me", json={"password": PASSWORD}).status_code == 204
    assert flat.tenant.get("/api/me").status_code == 401
    login = client.post("/api/auth/login", json={"email": flat.tenant.email, "password": PASSWORD})
    assert login.status_code == 401

    assert flat.landlord.get(f"/api/inspections/{exit_['id']}").status_code == 404
    kept = flat.landlord.get(f"/api/inspections/{detail['id']}").json()
    assert [s["display_name"] for s in kept["signatures"]] == ["Firmante anonimizado", "Andrés Ruiz"]
    members = flat.landlord.get(f"/api/properties/{flat.id}").json()["members"]
    assert "Usuario eliminado" in {m["display_name"] for m in members}

    text = _text(client.get(kept["report_url"]).content)
    assert "Lucía" not in text and seal["root_hash"] in text
    assert client.get(f"/api/public/verify/{detail['id']}").json()["result"] == "INTEGRO"
    check = client.post(f"/api/public/verify/{detail['id']}/pdf", files={"file": ("i.pdf", old_pdf)})
    assert check.json()["method"] == "BYTES"
    assert len(list((app.state.storage.root / "photos").iterdir())) == 1


def test_delete_account_without_sealed_data_removes_property(flat):
    inspection = flat.inspection()
    assert flat.landlord.delete("/api/me", json={"password": PASSWORD}).status_code == 204
    # el borrador lo creó la inquilina y el casero no participó: se conserva
    assert flat.tenant.get(f"/api/inspections/{inspection['id']}").status_code == 200
    assert flat.tenant.delete("/api/me", json={"password": PASSWORD}).status_code == 204


def test_delete_account_keeps_shared_drafts_and_resets_signatures(flat, app):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    assert flat.upload(inspection["id"], element, actor=flat.landlord).status_code == 201
    base = f"/api/inspections/{inspection['id']}"
    assert flat.tenant.post(f"{base}/comments", json={"element_id": None, "text": "Visto"}).status_code == 201
    drawn = base64.b64encode(image_bytes("PNG", (300, 90))).decode()
    body = {"full_name": "L", "accept": True, "version": flat.reload(inspection["id"])["version"]}
    assert flat.tenant.post(f"{base}/sign", json=body | {"drawn_png_base64": drawn}).status_code == 200

    assert flat.tenant.delete("/api/me", json={"password": PASSWORD}).status_code == 204

    kept = flat.landlord.get(base).json()
    assert (kept["status"], kept["signatures"], kept["version"]) == ("BORRADOR", [], body["version"] + 2)
    assert len(kept["rooms"][0]["elements"][0]["photos"]) == 1
    assert [c["author_role"] for c in kept["comments"]] == ["INQUILINO"]
    assert {e["actor_role"] for e in flat.landlord.get(f"{base}/events").json()} == {"INQUILINO", "CASERO"}
    members = flat.landlord.get(f"/api/properties/{flat.id}").json()["members"]
    assert [m["role"] for m in members] == ["CASERO"]
    signatures = app.state.storage.root / "signatures"
    assert not list(signatures.iterdir())


def test_seed_reproduces_demo_and_verifies(settings, client, tmp_path):
    demo = json.loads((settings.shared_dir / "demo-data.json").read_text(encoding="utf-8"))
    target = tmp_path / "entrada.pdf"
    seed.main(["--export-pdf", str(target)], settings=settings)
    seed.main([], settings=settings)  # idempotente
    entry = next(i for i in demo["inspections"] if i["kind"] == "ENTRADA")
    result = client.get(f"/api/public/verify/{entry['id']}").json()
    assert (result["result"], result["root_hash"]) == ("INTEGRO", entry["seal"]["root_hash"])
    assert entry["seal"]["root_hash"] in _text(target.read_bytes())

    user = demo["users"][0]
    login = client.post("/api/auth/login", json={"email": user["email"], "password": user["password"]}).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    exit_ = next(i for i in demo["inspections"] if i["kind"] == "SALIDA")
    comparison = client.get(f"/api/inspections/{exit_['id']}/comparison", headers=headers).json()
    assert comparison["summary"]["imputable"] >= 1


def test_seed_refuses_production(settings):
    secret = "x" * 40
    prod = settings.model_copy(update={"env": "prod", "jwt_secret": secret})
    with pytest.raises(SystemExit):
        seed.main([], settings=prod)


def test_delete_account_of_the_last_member_removes_untouched_drafts(flat, app):
    flat.inspection()
    assert flat.tenant.delete("/api/me", json={"password": PASSWORD}).status_code == 204
    assert flat.landlord.delete("/api/me", json={"password": PASSWORD}).status_code == 204
    with app.state.sessions() as session:
        for table in ("properties", "inspections", "audit_events", "rooms", "elements"):
            assert session.connection().exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one() == 0  # noqa: S608
