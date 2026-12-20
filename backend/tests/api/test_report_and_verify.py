from __future__ import annotations

import hashlib
import io
import sqlite3

import pytest
from pypdf import PdfReader

from .conftest import image_bytes


def _text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def _verify(client, inspection_id: str, **params) -> dict:
    return client.get(f"/api/public/verify/{inspection_id}", params=params).json()


def _check(client, inspection_id: str, kind: str, data: bytes) -> dict:
    url = f"/api/public/verify/{inspection_id}/{kind}"
    return client.post(url, files={"file": ("f", data, "application/octet-stream")}).json()


def _database(settings, *, drop_triggers: bool = False) -> sqlite3.Connection:
    """Conexión directa a SQLite; con drop_triggers se quitan los triggers (como quien tiene acceso a la BD)."""
    connection = sqlite3.connect(settings.database_url.removeprefix("sqlite:///"), isolation_level=None)
    if drop_triggers:
        for (name,) in connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'").fetchall():
            connection.execute(f"DROP TRIGGER {name}")
    return connection


def test_sealed_pdf_contains_hashes_signatures_and_root(flat, client):
    detail, seal, _ = flat.sealed_entry()
    response = client.get(detail["report_url"])
    assert response.headers["content-type"] == "application/pdf"
    assert hashlib.sha256(response.content).hexdigest() == seal["pdf_sha256"]
    text = _text(response.content)
    photo = detail["rooms"][0]["elements"][0]["photos"][0]
    for expected in (photo["sha256_stored"], photo["sha256_original"], seal["root_hash"], "Lucía Martín"):
        assert expected in text
    assert "BORRADOR" not in text


def test_draft_pdf_is_watermarked_and_escapes_markup(flat, client):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    assert flat.set_element(inspection["id"], element, "DANADO", '<b>roto</b> & "más" 😀').status_code == 200
    text = _text(client.get(flat.reload(inspection["id"])["report_url"]).content)
    assert "BORRADOR" in text
    assert '<b>roto</b> & "más" ?' in text


def test_public_verification_of_intact_inspection(flat, client):
    detail, seal, original = flat.sealed_entry()
    result = _verify(client, detail["id"], r=seal["root_hash"])
    assert (result["result"], result["problems"], result["qr_root_matches"]) == ("INTEGRO", [], True)
    assert result["photos"][0]["ok"] is True
    assert "Lucía" not in str(result) and "Calle Falsa" not in str(result)

    wrong = _verify(client, detail["id"], r="0" * 64)
    assert (wrong["result"], wrong["qr_root_matches"]) == ("MANIPULADO", False)
    assert wrong["problems"][0]["code"] == "QR_ROOT_MISMATCH"

    photo = detail["rooms"][0]["elements"][0]["photos"][0]
    assert _check(client, detail["id"], "photo", original)["matched_on"] == "ORIGINAL"
    stored = client.get(photo["url"]).content
    assert _check(client, detail["id"], "photo", stored) == {
        "match": True,
        "photo_id": photo["id"],
        "matched_on": "STORED",
    }
    assert _check(client, detail["id"], "photo", image_bytes(color=(1, 2, 3)))["match"] is False

    pdf = client.get(detail["report_url"]).content
    assert _check(client, detail["id"], "pdf", pdf) == {
        "match": True,
        "method": "BYTES",
        "root_in_pdf": seal["root_hash"],
    }
    assert _check(client, detail["id"], "pdf", pdf + b"\n%extra")["method"] == "ROOT"
    assert _check(client, detail["id"], "pdf", b"%PDF-1.4 otro")["match"] is False


def test_report_says_which_element_each_comment_is_about(flat, client):
    inspection = flat.inspection()
    room = inspection["rooms"][0]
    element = room["elements"][0]
    base = f"/api/inspections/{inspection['id']}/comments"
    assert flat.landlord.post(base, json={"element_id": element["id"], "text": "No estoy conforme"}).status_code == 201
    assert flat.tenant.post(base, json={"element_id": None, "text": "Visto"}).status_code == 201
    text = " ".join(_text(client.get(inspection["report_url"]).content).split())
    assert f"sobre {element['name']} · {room['name']}: No estoy conforme" in text
    assert "): Visto" in text


def test_unsealed_and_unknown(flat, client):
    inspection = flat.inspection()
    result = _verify(client, inspection["id"])
    assert (result["result"], result["root_hash"], result["photos"]) == ("NO_SELLADA", None, [])
    assert _check(client, inspection["id"], "photo", image_bytes())["match"] is False
    assert _check(client, inspection["id"], "pdf", b"x")["match"] is False
    assert client.get("/api/public/verify/no-existe").status_code == 404


def test_triggers_block_writes_on_sealed_data(flat, settings):
    detail, _, _ = flat.sealed_entry()
    database = _database(settings)
    for statement in (
        "UPDATE audit_events SET payload = '{}'",
        "DELETE FROM audit_events",
        "UPDATE inspections SET status = 'BORRADOR'",
        "DELETE FROM inspections",
    ):
        with pytest.raises(sqlite3.IntegrityError):
            database.execute(statement)
    database.close()
    assert detail["status"] == "CERRADA"


@pytest.mark.parametrize(
    ("statement", "code"),
    [
        ("UPDATE elements SET note = 'cambiada' WHERE status IS NOT NULL", "STATE_DIGEST"),
        ("UPDATE seals SET root_mac = replace(root_mac, substr(root_mac, 1, 8), '00000000')", "MAC_INVALID"),
        ("DELETE FROM seals", "CHAIN_BROKEN"),
    ],
)
def test_tampering_the_database_is_detected(flat, client, settings, statement, code):
    detail, _, _ = flat.sealed_entry()
    database = _database(settings, drop_triggers=True)
    database.execute(statement)
    database.close()
    result = _verify(client, detail["id"])
    assert result["result"] == "MANIPULADO"
    assert code in {p["code"] for p in result["problems"]}


def test_tampering_an_event_even_without_triggers(flat, client, settings):
    detail, _, _ = flat.sealed_entry()
    database = _database(settings)
    database.execute("DROP TRIGGER audit_events_no_update")
    database.execute("UPDATE audit_events SET payload = 'basura' WHERE seq = 2")
    database.close()
    result = _verify(client, detail["id"])
    assert {"seq": 2, "code": "EVENT_HASH"}.items() <= result["problems"][0].items()


@pytest.mark.parametrize(("content", "code"), [(b"otra cosa", "PHOTO_HASH"), (None, "PHOTO_MISSING")])
def test_tampering_a_photo_file_is_detected(flat, client, app, content, code):
    detail, _, _ = flat.sealed_entry()
    stored = next((app.state.storage.root / "photos").iterdir())
    if content is None:
        stored.unlink()
    else:
        stored.write_bytes(content)
    result = _verify(client, detail["id"])
    assert (result["result"], result["problems"][0]["code"], result["photos"][0]["ok"]) == ("MANIPULADO", code, False)


FAKE_PDF = b"%PDF-1.4 inventado: sin danos, fianza integra"


def _sealed_with_comment(flat) -> tuple[dict, dict, bytes]:
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]
    assert flat.set_element(inspection["id"], element["id"]).status_code == 200
    original = image_bytes()
    assert flat.upload(inspection["id"], element["id"], original).status_code == 201
    comment = {"element_id": None, "text": "La pared tiene un golpe."}
    assert flat.tenant.post(f"/api/inspections/{inspection['id']}/comments", json=comment).status_code == 201
    seal = flat.close(inspection["id"])
    return flat.reload(inspection["id"]), seal, original


@pytest.mark.parametrize(
    ("statement", "params", "code"),
    [
        ("UPDATE properties SET address = 'Otra calle 2'", (), "MAC_INVALID"),
        ("UPDATE properties SET reference = 'Otro piso'", (), "MAC_INVALID"),
        ("UPDATE properties SET contract_start = '2020-01-01'", (), "MAC_INVALID"),
        ("UPDATE properties SET deposit_cents = 100", (), "MAC_INVALID"),
        ("UPDATE seals SET pdf_sha256 = ?", (hashlib.sha256(FAKE_PDF).hexdigest(),), "MAC_INVALID"),
        ("UPDATE seals SET sealed_at = '2020-01-01T00:00:00.000Z'", (), "MAC_INVALID"),
        ("UPDATE signer_pii SET full_name = 'Otra Persona'", (), "STATE_DIGEST"),
        ("DELETE FROM signer_pii", (), "STATE_DIGEST"),
        ("UPDATE signatures SET signed_at = '2020-01-01T00:00:00.000Z'", (), "STATE_DIGEST"),
        ("UPDATE comments SET text = 'Sin golpes.'", (), "STATE_DIGEST"),
        ("DELETE FROM comments", (), "STATE_DIGEST"),
        (
            "INSERT INTO comments SELECT 'inventado', inspection_id, element_id, user_id, 'Todo bien.', created_at "
            "FROM comments",
            (),
            "STATE_DIGEST",
        ),
        ("UPDATE photos SET sha256_original = ?", ("a" * 64,), "STATE_DIGEST"),
    ],
)
def test_tampering_data_outside_the_state_digest_is_detected(flat, client, settings, statement, params, code):
    detail, _, original = _sealed_with_comment(flat)
    assert _verify(client, detail["id"])["result"] == "INTEGRO"
    database = _database(settings, drop_triggers=True)
    assert database.execute(statement, params).rowcount > 0
    database.close()
    result = _verify(client, detail["id"])
    assert result["result"] == "MANIPULADO"
    assert code in {p["code"] for p in result["problems"]}


def test_forged_pdf_is_never_authentic(flat, client, settings):
    detail, seal, _ = flat.sealed_entry()
    database = _database(settings, drop_triggers=True)
    database.execute("UPDATE seals SET pdf_sha256 = ?", (hashlib.sha256(FAKE_PDF).hexdigest(),))
    database.close()
    assert _check(client, detail["id"], "pdf", FAKE_PDF) == {"match": False, "method": None, "root_in_pdf": None}


def test_photo_with_rewritten_original_hash_is_not_confirmed(flat, client, settings):
    detail, _, _ = flat.sealed_entry()
    other = image_bytes(color=(1, 2, 3))
    database = _database(settings)
    database.execute("UPDATE photos SET sha256_original = ?", (hashlib.sha256(other).hexdigest(),))
    database.close()
    assert _check(client, detail["id"], "photo", other)["match"] is False
