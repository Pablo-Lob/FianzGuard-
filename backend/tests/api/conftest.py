from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app

PASSWORD = "Contrasena-Segura-1"


def image_bytes(fmt: str = "JPEG", size: tuple[int, int] = (1200, 900), color=(120, 90, 60), **options) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, fmt, **options)
    return buffer.getvalue()


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        env="test",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        storage_dir=tmp_path / "uploads",
    )


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


class Actor:
    def __init__(self, client: TestClient, email: str, name: str) -> None:
        response = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "display_name": name})
        assert response.status_code == 201, response.text
        body = response.json()
        self.client = client
        self.user_id = body["user"]["id"]
        self.email = email
        self.headers = {"Authorization": f"Bearer {body['access_token']}"}

    def get(self, url, **kwargs):
        return self.client.get(url, headers=self.headers, **kwargs)

    def post(self, url, **kwargs):
        return self.client.post(url, headers=self.headers, **kwargs)

    def patch(self, url, **kwargs):
        return self.client.patch(url, headers=self.headers, **kwargs)

    def delete(self, url, **kwargs):
        return self.client.request("DELETE", url, headers=self.headers, **kwargs)


class Flat:
    """Vivienda con inquilina y casero; utilidades para recorrer el flujo."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.tenant = Actor(client, "lucia@test.example", "Lucía")
        self.landlord = Actor(client, "andres@test.example", "Andrés")
        response = self.landlord.post(
            "/api/properties",
            json={
                "address": "Calle Falsa 1, Madrid",
                "reference": "Piso de prueba",
                "contract_start": "2026-09-01",
                "deposit_cents": 85000,
                "role": "CASERO",
            },
        )
        assert response.status_code == 201, response.text
        self.id = response.json()["id"]
        token = self.landlord.post(f"/api/properties/{self.id}/invitations").json()["token"]
        assert self.tenant.post(f"/api/invitations/{token}/accept").status_code == 200

    def inspection(self, kind: str = "ENTRADA") -> dict:
        body = {"kind": kind} if kind == "SALIDA" else {"kind": kind, "template_key": "estudio"}
        response = self.tenant.post(f"/api/properties/{self.id}/inspections", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    def reload(self, inspection_id: str) -> dict:
        return self.tenant.get(f"/api/inspections/{inspection_id}").json()

    def set_element(self, inspection_id: str, element_id: str, status: str = "BUENO", note: str = ""):
        version = self.reload(inspection_id)["version"]
        return self.tenant.patch(
            f"/api/inspections/{inspection_id}/elements/{element_id}",
            json={"status": status, "note": note, "version": version},
        )

    def upload(self, inspection_id: str, element_id: str, data: bytes | None = None, actor=None):
        return (actor or self.tenant).post(
            f"/api/inspections/{inspection_id}/elements/{element_id}/photos",
            files={"file": ("foto.jpg", data if data is not None else image_bytes(), "image/jpeg")},
        )

    def sign_both(self, inspection_id: str) -> None:
        for actor, name in ((self.tenant, "Lucía Martín"), (self.landlord, "Andrés Ruiz")):
            body = {"full_name": name, "accept": True, "version": self.reload(inspection_id)["version"]}
            response = actor.post(f"/api/inspections/{inspection_id}/sign", json=body)
            assert response.status_code == 200, response.text

    def close(self, inspection_id: str) -> dict:
        self.sign_both(inspection_id)
        response = self.tenant.post(f"/api/inspections/{inspection_id}/close")
        assert response.status_code == 200, response.text
        return response.json()

    def sealed_entry(self) -> tuple[dict, dict, bytes]:
        """Entrada con estados y una foto, cerrada. Devuelve (detalle, sello, bytes originales)."""
        inspection = self.inspection()
        element = inspection["rooms"][0]["elements"][0]
        original = image_bytes()
        assert self.set_element(inspection["id"], element["id"]).status_code == 200
        assert self.upload(inspection["id"], element["id"], original).status_code == 201
        seal = self.close(inspection["id"])
        return self.reload(inspection["id"]), seal, original


@pytest.fixture
def flat(client) -> Flat:
    return Flat(client)
