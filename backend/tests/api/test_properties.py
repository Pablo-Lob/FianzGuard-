from __future__ import annotations

from app.clock import now_ts
from app.models import Invitation

from .conftest import Actor


def _property(actor: Actor, role: str = "INQUILINO", **changes):
    body = {
        "address": "Calle Falsa 1",
        "reference": "Piso",
        "contract_start": "2026-09-01",
        "deposit_cents": 85000,
        "role": role,
    } | changes
    return actor.post("/api/properties", json=body)


def test_create_and_list(client):
    actor = Actor(client, "ana@test.example", "Ana")
    created = _property(actor).json()
    assert created["my_role"] == "INQUILINO"
    assert created["members"] == [{"user_id": actor.user_id, "display_name": "Ana", "role": "INQUILINO"}]
    assert [p["id"] for p in actor.get("/api/properties").json()] == [created["id"]]


def test_typed_integers_are_strict(client):
    actor = Actor(client, "ana@test.example", "Ana")
    for value in ("85000", 850.0, True, -1, 2**53):
        response = _property(actor, deposit_cents=value)
        assert response.status_code == 422, value
        assert response.json()["fields"][0]["field"] == "deposit_cents"


def test_text_is_normalized_and_controls_rejected(client):
    actor = Actor(client, "ana@test.example", "Ana")
    assert _property(actor, reference="Lavapie\u0301s").json()["reference"] == "Lavapi\u00e9s"
    assert _property(actor, reference="a\u0007b").status_code == 422
    assert _property(actor, contract_start="2026-02-30").status_code == 422


def test_invitation_is_single_use(client):
    owner = Actor(client, "ana@test.example", "Ana")
    guest = Actor(client, "bea@test.example", "Bea")
    third = Actor(client, "carla@test.example", "Carla")
    property_id = _property(owner).json()["id"]
    invitation = owner.post(f"/api/properties/{property_id}/invitations").json()
    assert invitation["role"] == "CASERO"
    assert invitation["url"].endswith(f"/#/invite/{invitation['token']}")

    preview = client.get(f"/api/invitations/{invitation['token']}").json()
    assert preview["inviter_name"] == "Ana"
    accepted = guest.post(f"/api/invitations/{invitation['token']}/accept")
    assert accepted.status_code == 200
    assert accepted.json()["my_role"] == "CASERO"

    again = third.post(f"/api/invitations/{invitation['token']}/accept")
    assert (again.status_code, again.json()["code"]) == (409, "INVITATION_USED")
    full = owner.post(f"/api/properties/{property_id}/invitations")
    assert (full.status_code, full.json()["code"]) == (409, "ROLE_TAKEN")


def test_invitation_expired_unknown_and_role_taken(client, app):
    owner = Actor(client, "ana@test.example", "Ana")
    guest = Actor(client, "bea@test.example", "Bea")
    property_id = _property(owner).json()["id"]
    first = owner.post(f"/api/properties/{property_id}/invitations").json()["token"]
    second = owner.post(f"/api/properties/{property_id}/invitations").json()["token"]
    own = owner.post(f"/api/invitations/{first}/accept")
    assert (own.status_code, own.json()["code"]) == (409, "ROLE_TAKEN")
    assert guest.post(f"/api/invitations/{first}/accept").status_code == 200
    taken = Actor(client, "carla@test.example", "Carla").post(f"/api/invitations/{second}/accept")
    assert taken.json()["code"] == "ROLE_TAKEN"

    with app.state.sessions() as session:
        session.query(Invitation).filter(Invitation.used_at.is_(None)).update({"expires_at": now_ts()})
        session.commit()
    expired = client.get(f"/api/invitations/{second}")
    assert (expired.status_code, expired.json()["code"]) == (410, "INVITATION_EXPIRED")
    assert client.get("/api/invitations/inventado").status_code == 404


def test_isolation_returns_404(flat, client):
    detail, _, original = flat.sealed_entry()
    stranger = Actor(client, "eva@test.example", "Eva")
    inspection = detail["id"]
    element = detail["rooms"][0]["elements"][0]
    base = f"/api/inspections/{inspection}"
    responses = [
        stranger.get(f"/api/properties/{flat.id}"),
        stranger.post(f"/api/properties/{flat.id}/invitations"),
        stranger.post(f"/api/properties/{flat.id}/inspections", json={"kind": "SALIDA"}),
        stranger.get(base),
        stranger.get(f"{base}/events"),
        stranger.get(f"{base}/comparison"),
        stranger.patch(f"{base}/elements/{element['id']}", json={"status": "FALTA", "note": "", "version": 1}),
        flat.upload(inspection, element["id"], original, actor=stranger),
        stranger.delete(f"{base}/photos/{element['photos'][0]['id']}"),
        stranger.post(f"{base}/comments", json={"element_id": None, "text": "hola"}),
        stranger.post(f"{base}/sign", json={"full_name": "Eva", "accept": True, "version": 1}),
        stranger.post(f"{base}/close"),
    ]
    assert [r.status_code for r in responses] == [404] * len(responses)
    assert stranger.get("/api/properties").json() == []
