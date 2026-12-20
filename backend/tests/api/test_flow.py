from __future__ import annotations

import base64

from .conftest import image_bytes


def test_entry_to_exit_flow_and_comparison(flat, client):
    detail, seal, _ = flat.sealed_entry()
    assert detail["status"] == "CERRADA"
    assert detail["next_signer"] is None
    assert [s["display_name"] for s in detail["signatures"]] == ["Lucía Martín", "Andrés Ruiz"]
    assert seal["photo_count"] == 1
    assert seal["verify_url"].endswith(f"/#/verify/{detail['id']}?r={seal['root_hash']}")

    events = flat.landlord.get(f"/api/inspections/{detail['id']}/events").json()
    assert [e["type"] for e in events] == [
        "INSPECCION_CREADA",
        "ELEMENTO_ACTUALIZADO",
        "FOTO_ANADIDA",
        "FIRMADA",
        "FIRMADA",
        "CERRADA",
    ]
    assert seal["event_count"] == len(events)
    assert events[-1]["actor_role"] == "INQUILINO"

    exit_ = flat.inspection("SALIDA")
    assert exit_["based_on"] == detail["id"]
    assert [r["name"] for r in exit_["rooms"]] == [r["name"] for r in detail["rooms"]]
    first = exit_["rooms"][0]["elements"]
    assert flat.set_element(exit_["id"], first[0]["id"], "DANADO", "Golpe").status_code == 200
    assert flat.set_element(exit_["id"], first[1]["id"], "BUENO").status_code == 200

    comparison = flat.tenant.get(f"/api/inspections/{exit_['id']}/comparison").json()
    assert comparison["deposit_cents"] == 85000
    damaged, unreviewed = comparison["items"][0], comparison["items"][1]
    assert (damaged["change"], damaged["imputable"], damaged["exit_note"]) == ("EMPEORA", True, "Golpe")
    assert len(damaged["entry_photos"]) == 1
    assert unreviewed["change"] == "SIN_DATOS"
    assert comparison["summary"] == {"worsened": 1, "imputable": 1, "wear": 0}

    wrong = flat.tenant.get(f"/api/inspections/{detail['id']}/comparison")
    assert wrong.json()["code"] == "INVALID_STATE"
    summary = flat.tenant.get(f"/api/properties/{flat.id}").json()
    assert summary["entry"]["status"] == "CERRADA"
    assert summary["exit"]["progress"]["done"] == 2


def test_exit_needs_sealed_entry_and_kinds_are_unique(flat):
    url = f"/api/properties/{flat.id}/inspections"
    assert flat.tenant.post(url, json={"kind": "SALIDA"}).json()["code"] == "INVALID_STATE"
    assert flat.tenant.post(url, json={"kind": "ENTRADA"}).status_code == 422
    assert flat.tenant.post(url, json={"kind": "ENTRADA", "template_key": "castillo"}).status_code == 422
    flat.inspection()
    assert flat.tenant.post(url, json={"kind": "SALIDA"}).json()["code"] == "INVALID_STATE"
    repeated = flat.tenant.post(url, json={"kind": "ENTRADA", "template_key": "estudio"})
    assert (repeated.status_code, repeated.json()["code"]) == (409, "INVALID_STATE")


def test_signing_order_and_close_preconditions(flat):
    inspection = flat.inspection()
    base = f"/api/inspections/{inspection['id']}"
    body = {"full_name": "Nombre", "accept": True, "version": 1}
    assert flat.landlord.post(f"{base}/sign", json=body).json()["code"] == "INVALID_STATE"
    assert flat.tenant.post(f"{base}/sign", json=body | {"accept": False}).status_code == 422
    assert flat.tenant.post(f"{base}/sign", json=body | {"accept": "true"}).status_code == 422
    assert flat.tenant.post(f"{base}/close").json()["code"] == "INVALID_STATE"
    signed = flat.tenant.post(f"{base}/sign", json=body).json()
    assert (signed["status"], signed["next_signer"]) == ("FIRMADA_INQUILINO", "CASERO")
    body["version"] = signed["version"]
    assert flat.tenant.post(f"{base}/sign", json=body).json()["code"] == "INVALID_STATE"
    assert flat.tenant.post(f"{base}/close").json()["code"] == "INVALID_STATE"


def test_editing_resets_signatures_but_comments_do_not(flat, app):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    base = f"/api/inspections/{inspection['id']}"
    drawn = "data:image/png;base64," + base64.b64encode(image_bytes("PNG", (200, 80))).decode()
    body = {"full_name": "Lucía", "accept": True, "version": 1, "drawn_png_base64": drawn}
    assert flat.tenant.post(f"{base}/sign", json=body).status_code == 200
    comment = flat.landlord.post(f"{base}/comments", json={"element_id": element, "text": "Vale"})
    assert (comment.status_code, comment.json()["author_role"]) == (201, "CASERO")
    assert flat.reload(inspection["id"])["status"] == "FIRMADA_INQUILINO"

    signatures = app.state.storage.root / "signatures"
    assert len(list(signatures.iterdir())) == 1
    assert flat.set_element(inspection["id"], element, "FALTA").status_code == 200
    after = flat.reload(inspection["id"])
    assert (after["status"], after["signatures"]) == ("BORRADOR", [])
    assert list(signatures.iterdir()) == []
    types = [e["type"] for e in flat.tenant.get(f"{base}/events").json()]
    assert types[-2:] == ["FIRMAS_REINICIADAS", "ELEMENTO_ACTUALIZADO"]


def test_cannot_sign_a_version_not_seen(flat):
    inspection = flat.inspection()
    base = f"/api/inspections/{inspection['id']}"
    element = inspection["rooms"][0]["elements"][0]["id"]
    assert flat.upload(inspection["id"], element, actor=flat.landlord).status_code == 201
    stale = flat.tenant.post(f"{base}/sign", json={"full_name": "L", "accept": True, "version": inspection["version"]})
    assert (stale.status_code, stale.json()["code"]) == (409, "VERSION_CONFLICT")
    for wrong in ({}, {"version": 0}, {"version": "2"}):
        assert flat.tenant.post(f"{base}/sign", json={"full_name": "L", "accept": True} | wrong).status_code == 422
    assert flat.reload(inspection["id"])["signatures"] == []


def test_oversized_drawn_signature_is_rejected_before_decoding(flat):
    base = f"/api/inspections/{flat.inspection()['id']}"
    for size in ((2001, 10), (10, 1001)):
        drawn = base64.b64encode(image_bytes("PNG", size)).decode()
        body = {"full_name": "L", "accept": True, "version": 1, "drawn_png_base64": drawn}
        response = flat.tenant.post(f"{base}/sign", json=body)
        assert (response.status_code, response.json()["code"]) == (400, "INVALID_FILE")


def test_invalid_drawn_signature(flat):
    base = f"/api/inspections/{flat.inspection()['id']}"
    for drawn in ("no es base64 %%", base64.b64encode(image_bytes("JPEG")).decode()):
        response = flat.tenant.post(
            f"{base}/sign", json={"full_name": "L", "accept": True, "version": 1, "drawn_png_base64": drawn}
        )
        assert response.status_code == 422


def test_version_conflict(flat):
    inspection = flat.inspection()
    element = inspection["rooms"][0]["elements"][0]["id"]
    url = f"/api/inspections/{inspection['id']}/elements/{element}"
    body = {"status": "BUENO", "note": "", "version": inspection["version"]}
    assert flat.tenant.patch(url, json=body).status_code == 200
    stale = flat.landlord.patch(url, json=body)
    assert (stale.status_code, stale.json()["code"]) == (409, "VERSION_CONFLICT")
    assert flat.tenant.patch(url, json=body | {"version": "2"}).status_code == 422


def test_every_write_is_409_after_sealing(flat):
    detail, _, original = flat.sealed_entry()
    element = detail["rooms"][0]["elements"][0]
    base = f"/api/inspections/{detail['id']}"
    responses = [
        flat.tenant.patch(
            f"{base}/elements/{element['id']}",
            json={"status": "FALTA", "note": "", "version": detail["version"]},
        ),
        flat.upload(detail["id"], element["id"], original),
        flat.tenant.delete(f"{base}/photos/{element['photos'][0]['id']}"),
        flat.tenant.post(f"{base}/comments", json={"element_id": None, "text": "tarde"}),
        flat.tenant.post(f"{base}/sign", json={"full_name": "L", "accept": True, "version": detail["version"]}),
        flat.tenant.post(f"{base}/close"),
    ]
    assert [(r.status_code, r.json()["code"]) for r in responses] == [(409, "INSPECTION_SEALED")] * len(responses)


def test_foreign_ids_inside_own_inspection_are_404(flat):
    inspection = flat.inspection()
    base = f"/api/inspections/{inspection['id']}"
    assert flat.upload(inspection["id"], "otro").status_code == 404
    assert flat.tenant.delete(f"{base}/photos/otra").status_code == 404
    comment = flat.tenant.post(f"{base}/comments", json={"element_id": "otro", "text": "x"})
    assert comment.status_code == 404
