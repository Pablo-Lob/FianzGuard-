"""Endurecimiento: verificación robusta, cierre seguro, triggers del sello, límites tras NFC y ficheros huérfanos."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import event

from app import schemas
from app.db import POSTGRES_TRIGGERS
from app.domain.canonical import canonical
from app.domain.chain import event_hash, genesis_hash

from .conftest import PASSWORD, image_bytes
from .test_report_and_verify import _database, _verify

ROOT = Path(__file__).resolve().parents[3]


def _problems(result: dict) -> set[tuple[str, str]]:
    return {(p["code"], p["detail"]) for p in result["problems"]}


def _rewrite_chain(database: sqlite3.Connection, inspection_id: str, mutate, *, drop_closing: bool = False) -> None:
    """Reescribe y re-hashea la cadena entera (acceso directo a la BD, sin triggers)."""
    rows = database.execute(
        "SELECT seq, type, actor_id, occurred_at, payload FROM audit_events WHERE inspection_id = ? ORDER BY seq",
        (inspection_id,),
    ).fetchall()
    events = [
        {"type": t, "actor": a, "at": at, "data": json.loads(p)["data"]}
        for _, t, a, at, p in rows
        if not (drop_closing and t == "CERRADA")
    ]
    mutate(events)
    database.execute("DELETE FROM audit_events WHERE inspection_id = ?", (inspection_id,))
    prev = genesis_hash(inspection_id)
    for seq, item in enumerate(events, start=1):
        body = {"v": 1, "inspection_id": inspection_id, "seq": seq, **item}
        current = event_hash(prev, body)
        database.execute(
            "INSERT INTO audit_events(id, inspection_id, seq, type, actor_id, occurred_at, payload, prev_hash, hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"e{seq}", inspection_id, seq, item["type"], item["actor"], item["at"], canonical(body), prev, current),
        )
        prev = current


# --- R2: sello ausente --------------------------------------------------------------------------------------------


def test_missing_seal_with_closing_event_is_tampered_even_if_status_was_reset(flat, client, settings):
    detail, _, _ = flat.sealed_entry()
    database = _database(settings, drop_triggers=True)
    database.execute("DELETE FROM seals")
    database.execute("UPDATE inspections SET status = 'BORRADOR'")
    database.close()
    result = _verify(client, detail["id"])
    assert result["result"] == "MANIPULADO"
    assert ("CHAIN_BROKEN", "falta el sello") in _problems(result)


# --- R3 y R4: filas de fotos frente a la cadena ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "statement",
    ["UPDATE photos SET created_at = '2020-01-01T00:00:00.000Z'", "UPDATE photos SET uploaded_by = 'otro-usuario'"],
)
def test_photo_author_and_date_must_match_the_chain(flat, client, settings, statement):
    detail, _, _ = flat.sealed_entry()
    assert _verify(client, detail["id"])["result"] == "INTEGRO"
    database = _database(settings)
    database.execute(statement)
    database.close()
    result = _verify(client, detail["id"])
    photo_id = detail["rooms"][0]["elements"][0]["photos"][0]["id"]
    assert result["result"] == "MANIPULADO"
    assert [(p["code"], p["detail"], p["photo_id"]) for p in result["problems"]] == [
        ("STATE_DIGEST", "los datos de la foto no coinciden con la cadena", photo_id)
    ]


def test_live_photo_row_that_is_not_in_the_chain(flat, client, settings):
    detail, _, _ = flat.sealed_entry()
    database = _database(settings)
    columns = [row[1] for row in database.execute("PRAGMA table_info(photos)")]
    row = dict(zip(columns, database.execute("SELECT * FROM photos").fetchone(), strict=True))
    row["id"] = "ffffffff-0000-0000-0000-000000000000"
    row["storage_key"], row["thumb_key"] = "photos/" + "a" * 32 + ".jpg", "thumbs/" + "b" * 32 + ".jpg"  # únicos
    insert = f"INSERT INTO photos({','.join(row)}) VALUES ({','.join('?' * len(row))})"  # noqa: S608
    database.execute(insert, list(row.values()))
    database.close()
    result = _verify(client, detail["id"])
    assert result["result"] == "MANIPULADO"
    assert [p["photo_id"] for p in result["problems"] if p["detail"] == "la foto no está en la cadena"] == [
        "ffffffff-0000-0000-0000-000000000000"
    ]


# --- R5: la verificación pública nunca da 500 -------------------------------------------------------------------


def _assert_public_endpoints_survive(client, inspection_id: str, original: bytes) -> dict:
    result = client.get(f"/api/public/verify/{inspection_id}")
    assert result.status_code == 200
    photo = client.post(f"/api/public/verify/{inspection_id}/photo", files={"file": ("f", original, "image/jpeg")})
    assert photo.status_code == 200
    pdf = client.post(f"/api/public/verify/{inspection_id}/pdf", files={"file": ("f", b"%PDF-1.4", "application/pdf")})
    assert pdf.status_code == 200
    return result.json()


def test_invalid_storage_key_is_a_missing_file(flat, client, settings):
    detail, _, original = flat.sealed_entry()
    database = _database(settings)
    database.execute("UPDATE photos SET storage_key = '../../etc/passwd'")
    database.close()
    result = _assert_public_endpoints_survive(client, detail["id"], original)
    assert result["result"] == "MANIPULADO"
    assert "PHOTO_MISSING" in {p["code"] for p in result["problems"]}


def test_storage_oserror_is_a_missing_file(flat, client, app, caplog):
    detail, _, original = flat.sealed_entry()

    def broken(_key: str):
        raise PermissionError("disco no disponible")

    app.state.storage.get = broken
    with caplog.at_level("WARNING"):
        result = _assert_public_endpoints_survive(client, detail["id"], original)
    assert result["result"] == "MANIPULADO"
    assert "PHOTO_MISSING" in {p["code"] for p in result["problems"]}
    assert "No se puede leer la foto" in caplog.text


def _photo_event(events: list[dict]) -> dict:
    return next(e for e in events if e["type"] == "FOTO_ANADIDA")


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda e: e["data"].update(photo_id=["x"]),
        lambda e: e["data"].pop("photo_id"),
        lambda e: e["data"].pop("sha256_stored"),
        lambda e: e["data"].update(sha256_stored={"a": 1}),
    ],
    ids=["photo_id lista", "sin photo_id", "sin sha256_stored", "sha256_stored objeto"],
)
def test_rehashed_chain_with_malformed_photo_event(flat, client, settings, corrupt):
    detail, _, original = flat.sealed_entry()
    database = _database(settings, drop_triggers=True)
    _rewrite_chain(database, detail["id"], lambda events: corrupt(_photo_event(events)))
    database.close()
    result = _assert_public_endpoints_survive(client, detail["id"], original)
    assert result["result"] == "MANIPULADO"


def test_rehashed_chain_with_event_data_not_an_object_or_list_ids(flat, client, settings):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    assert flat.upload(inspection["id"], element).status_code == 201
    comment = {"element_id": None, "text": "Comentario."}
    assert flat.tenant.post(f"/api/inspections/{inspection['id']}/comments", json=comment).status_code == 201
    flat.close(inspection["id"])
    database = _database(settings, drop_triggers=True)

    def corrupt(events: list[dict]) -> None:
        next(e for e in events if e["type"] == "COMENTARIO_ANADIDO")["data"] = []
        _photo_event(events)["data"] = "texto"
        next(e for e in events if e["type"] == "ELEMENTO_ACTUALIZADO" or e["type"] == "FIRMADA")["data"] = None

    _rewrite_chain(database, inspection["id"], corrupt)
    database.close()
    result = _assert_public_endpoints_survive(flat.client, inspection["id"], image_bytes())
    assert result["result"] == "MANIPULADO"


def test_rehashed_chain_with_list_ids_in_comment_and_removal(flat, client, settings):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    comment = {"element_id": None, "text": "Comentario."}
    assert flat.tenant.post(f"/api/inspections/{inspection['id']}/comments", json=comment).status_code == 201
    flat.close(inspection["id"])
    database = _database(settings, drop_triggers=True)

    def corrupt(events: list[dict]) -> None:
        next(e for e in events if e["type"] == "COMENTARIO_ANADIDO")["data"]["comment_id"] = ["c"]
        events.insert(1, {**events[0], "type": "FOTO_RETIRADA", "data": {"photo_id": ["p"]}})

    _rewrite_chain(database, inspection["id"], corrupt)
    database.close()
    result = _assert_public_endpoints_survive(client, inspection["id"], image_bytes())
    assert result["result"] == "MANIPULADO"
    assert element  # la estancia existe; solo se comprueba que no hay 500


# --- R6: longitud tras NFC ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "field", "limit"),
    [
        (schemas.ElementPatch, "note", 1000),
        (schemas.CommentIn, "text", 1000),
        (schemas.SignIn, "full_name", 120),
        (schemas.PropertyIn, "address", 200),
        (schemas.PropertyIn, "reference", 80),
        (schemas.RegisterIn, "display_name", 60),
    ],
)
def test_max_length_is_checked_after_nfc_normalisation(model, field, limit):
    base = {
        schemas.ElementPatch: {"status": "BUENO", "note": "", "version": 1},
        schemas.CommentIn: {"element_id": None, "text": "x"},
        schemas.SignIn: {"full_name": "x", "accept": True, "version": 1},
        schemas.PropertyIn: {
            "address": "x",
            "reference": "x",
            "contract_start": "2026-01-01",
            "deposit_cents": 1,
            "role": "CASERO",
        },
        schemas.RegisterIn: {"email": "a@b.es", "password": PASSWORD, "display_name": "x"},
    }[model]
    # U+0344 pasa a dos caracteres en NFC: limit // 2 caben justo; uno más no
    assert getattr(model(**{**base, field: "\u0344" * (limit // 2)}), field) == "\u0308\u0301" * (limit // 2)
    with pytest.raises(ValidationError, match="no puede superar"):
        model(**{**base, field: "\u0344" * (limit // 2 + 1)})


def test_note_too_long_after_nfc_is_422(flat):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    response = flat.set_element(inspection["id"], element, "BUENO", "\u0344" * 1000)
    assert response.status_code == 422
    assert flat.set_element(inspection["id"], element, "BUENO", "\u0344" * 500).status_code == 200


# --- R7: bloqueos de la baja de cuenta -----------------------------------------------------------------------------


def test_delete_account_locks_properties_before_inspections(flat, app):
    flat.inspection()
    locked: list[str] = []

    def spy(state) -> None:
        statement = state.statement
        if state.is_select and getattr(statement, "_for_update_arg", None) is not None:
            locked.append(statement.column_descriptions[0]["entity"].__name__)

    event.listen(app.state.sessions, "do_orm_execute", spy)
    assert flat.tenant.delete("/api/me", json={"password": PASSWORD}).status_code == 204
    assert locked == ["Property", "Inspection"]


# --- R8: cierre seguro -----------------------------------------------------------------------------------------------


def _reports(app) -> list[Path]:
    return list((app.state.storage.root / "reports").glob("*")) if (app.state.storage.root / "reports").exists() else []


def _count(settings, table: str) -> int:
    database = _database(settings)
    try:
        return database.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608
    finally:
        database.close()


def _reopen(database: sqlite3.Connection, inspection_id: str) -> None:
    """El atacante borra el sello y deja la inspección lista para volver a cerrarla desde la aplicación."""
    database.execute("DELETE FROM seals")
    database.execute("UPDATE inspections SET status = 'FIRMADA_AMBOS', closed_at = NULL WHERE id = ?", (inspection_id,))


def _forge_note(events: list[dict]) -> None:
    next(e for e in events if e["type"] == "ELEMENTO_ACTUALIZADO")["data"]["note"] = "NOTA FALSIFICADA"


def test_reseal_attack_with_old_closing_event_is_rejected(flat, client, settings, app):
    # Ataque de "re-sellado": quien tiene acceso a la BD (sin triggers) reescribe y re-hashea la cadena con una
    # nota cambiada, borra el sello y deja la inspección como FIRMADA_AMBOS. Si deja el CERRADA antiguo, /close
    # lo detecta (la cadena ya tiene un cierre) y responde 409 sin tocar nada.
    detail, _, _ = flat.sealed_entry()
    database = _database(settings, drop_triggers=True)
    _rewrite_chain(database, detail["id"], _forge_note)
    _reopen(database, detail["id"])
    database.close()
    events, pdfs = _count(settings, "audit_events"), _reports(app)
    response = flat.tenant.post(f"/api/inspections/{detail['id']}/close")
    assert (response.status_code, response.json()["code"]) == (409, "INVALID_STATE")
    assert (_count(settings, "seals"), _count(settings, "audit_events"), _reports(app)) == (0, events, pdfs)


def test_reseal_attack_removing_the_closing_event_is_only_caught_by_the_printed_root(flat, client, settings):
    # Limitación documentada (ADR-0011): si el atacante también quita el CERRADA antiguo, la aplicación vuelve a
    # sellar la cadena falsificada y la verificación por sí sola da INTEGRO. Lo que lo delata es el root impreso en
    # el PDF/QR que guardan las partes: verificar con ?r=<raíz antigua> da MANIPULADO con QR_ROOT_MISMATCH.
    detail, seal, _ = flat.sealed_entry()
    database = _database(settings, drop_triggers=True)
    _rewrite_chain(database, detail["id"], _forge_note, drop_closing=True)
    database.execute("UPDATE elements SET note = 'NOTA FALSIFICADA' WHERE note = ''")
    _reopen(database, detail["id"])
    database.close()
    resealed = flat.tenant.post(f"/api/inspections/{detail['id']}/close")
    assert resealed.status_code == 200
    assert resealed.json()["root_hash"] != seal["root_hash"]
    assert _verify(client, detail["id"])["result"] == "INTEGRO"
    old = _verify(client, detail["id"], r=seal["root_hash"])
    assert (old["result"], old["qr_root_matches"]) == ("MANIPULADO", False)
    assert "QR_ROOT_MISMATCH" in {p["code"] for p in old["problems"]}


def test_close_rejects_a_broken_chain(flat, client, settings, app):
    detail, _, _ = flat.sealed_entry()
    database = _database(settings, drop_triggers=True)
    database.execute("UPDATE audit_events SET payload = 'basura' WHERE seq = 2")
    _reopen(database, detail["id"])
    database.close()
    events, pdfs = _count(settings, "audit_events"), _reports(app)
    response = flat.tenant.post(f"/api/inspections/{detail['id']}/close")
    assert (response.status_code, response.json()["code"]) == (409, "INVALID_STATE")
    assert "íntegra" in response.json()["message"]
    assert (_count(settings, "seals"), _count(settings, "audit_events"), _reports(app)) == (0, events, pdfs)


@pytest.mark.parametrize("tamper", ["otra cosa", None], ids=["hash distinto", "fichero ausente"])
def test_close_rejects_a_photo_that_changed_on_disk(flat, settings, app, tamper):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    assert flat.set_element(inspection["id"], element).status_code == 200
    assert flat.upload(inspection["id"], element).status_code == 201
    flat.sign_both(inspection["id"])
    stored = next((app.state.storage.root / "photos").iterdir())
    stored.write_bytes(tamper.encode()) if tamper else stored.unlink()
    events = _count(settings, "audit_events")
    response = flat.tenant.post(f"/api/inspections/{inspection['id']}/close")
    assert (response.status_code, response.json()["code"]) == (409, "INVALID_STATE")
    assert "foto" in response.json()["message"]
    assert (_count(settings, "seals"), _count(settings, "audit_events"), _reports(app)) == (0, events, [])
    assert flat.reload(inspection["id"])["status"] == "FIRMADA_AMBOS"


def test_pdf_is_not_left_behind_when_sealing_fails_after_writing_it(flat, settings, app, monkeypatch):
    inspection = flat.inspection()
    flat.sign_both(inspection["id"])

    def explode(*_args, **_kwargs):
        raise RuntimeError("fallo tras escribir el PDF")

    monkeypatch.setattr("app.services.sealing.seal_mac", explode)
    with pytest.raises(RuntimeError, match="tras escribir"):
        flat.tenant.post(f"/api/inspections/{inspection['id']}/close")
    assert (_reports(app), _count(settings, "seals")) == ([], 0)
    monkeypatch.undo()
    assert flat.tenant.post(f"/api/inspections/{inspection['id']}/close").status_code == 200


def test_upload_does_not_leave_a_photo_behind_when_the_thumbnail_write_fails(flat, settings, app, monkeypatch):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    real_put = app.state.storage.put

    def put(key: str, data: bytes) -> None:
        if key.startswith("thumbs/"):
            raise OSError("disco lleno")
        real_put(key, data)

    monkeypatch.setattr(app.state.storage, "put", put)
    with pytest.raises(OSError, match="disco lleno"):
        flat.upload(inspection["id"], element)
    assert list(app.state.storage.root.rglob("*.*")) == []
    assert _count(settings, "photos") == 0
    assert len(flat.tenant.get(f"/api/inspections/{inspection['id']}/events").json()) == 1


# --- R9: triggers del sello ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "column",
    ["inspection_id", "root_hash", "root_mac", "pdf_sha256", "sealed_at", "event_count", "photo_count", "state_digest"],
)
def test_seal_columns_cannot_be_updated(flat, settings, column):
    detail, _, _ = flat.sealed_entry()
    database = _database(settings)
    with pytest.raises(sqlite3.IntegrityError, match="seals es inmutable"):
        database.execute(f"UPDATE seals SET {column} = {'99' if 'count' in column else repr('x' * 8)}")  # noqa: S608
    with pytest.raises(sqlite3.IntegrityError, match="seals es inmutable"):
        database.execute("DELETE FROM seals")
    assert database.execute("SELECT COUNT(*) FROM seals WHERE inspection_id = ?", (detail["id"],)).fetchone() == (1,)
    database.close()


def test_pdf_key_can_still_change(flat, settings):
    flat.sealed_entry()
    database = _database(settings)
    database.execute("UPDATE seals SET pdf_key = NULL")
    database.execute("UPDATE seals SET pdf_key = 'reports/" + "a" * 32 + ".pdf'")
    database.execute("UPDATE seals SET root_hash = root_hash")  # sin cambio de valor no cuenta
    database.close()


def test_postgres_has_equivalent_seal_triggers():
    statements = [s for s in POSTGRES_TRIGGERS if "ON seals" in s]
    assert len(statements) == 2
    update = next(s for s in statements if "BEFORE UPDATE" in s)
    for column in ("root_hash", "root_mac", "pdf_sha256", "sealed_at", "event_count", "photo_count", "state_digest"):
        assert f"OLD.{column} IS DISTINCT FROM NEW.{column}" in update
    assert "pdf_key" not in update
    assert any("BEFORE DELETE ON seals" in s for s in statements)


# --- R10: despliegue --------------------------------------------------------------------------------------------------


def test_api_image_defaults_to_prod_and_compose_drops_capabilities():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    api_stage = dockerfile.split("AS api", 1)[1].split("AS web", 1)[0]
    assert re.search(r"^\s*FG_ENV=prod\b", api_stage, re.MULTILINE)
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    services = re.split(r"^  (?=[a-z]+:\n)", compose.split("services:", 1)[1].split("\nvolumes:", 1)[0], flags=re.M)
    by_name = {block.split(":", 1)[0]: block for block in services if block.strip()}
    assert "no-new-privileges:true" in by_name["api"] and "cap_drop:\n      - ALL" in by_name["api"]
    for name in ("web", "db"):
        assert "cap_drop" not in by_name[name] and "no-new-privileges" not in by_name[name]


def test_security_headers_without_hsts_outside_prod(client):
    response = client.get("/api/health")
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "Strict-Transport-Security" not in response.headers


def test_hsts_only_in_prod(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    strong = "x" * 40
    prod = Settings(
        env="prod",
        database_url=f"sqlite:///{(tmp_path / 'p.db').as_posix()}",
        storage_dir=tmp_path / "u",
        jwt_secret=strong,
        seal_key=strong + "1",
        url_signing_key=strong + "2",
    )
    with TestClient(create_app(prod)) as prod_client:
        header = prod_client.get("/api/health").headers["Strict-Transport-Security"]
    assert "max-age=" in header
