from __future__ import annotations

import hashlib
import io
from urllib.parse import urlsplit

import pytest
from PIL import Image

from .conftest import image_bytes


def _with_exif() -> bytes:
    exif = Image.Exif()
    exif[0x0112] = 6  # orientación: girar 90 grados
    exif[0x010F] = "CamaraSecreta"
    exif.get_ifd(0x8825)[2] = (40.0, 24.0, 0.0)  # GPSLatitude
    return image_bytes("JPEG", (1600, 1000), exif=exif.tobytes(), comment=b"comentario-privado")


def _slot(flat):
    inspection = flat.inspection()
    return inspection["id"], inspection["rooms"][0]["elements"][0]["id"]


def test_upload_strips_metadata_and_serves_signed_urls(flat, client):
    inspection, element = _slot(flat)
    original = _with_exif()
    assert b"CamaraSecreta" in original
    photo = flat.upload(inspection, element, original).json()
    assert photo["sha256_original"] == hashlib.sha256(original).hexdigest()
    assert (photo["width"], photo["height"], photo["mime"]) == (1000, 1600, "image/jpeg")

    full = client.get(photo["url"])
    assert full.status_code == 200
    assert hashlib.sha256(full.content).hexdigest() == photo["sha256_stored"]
    assert b"CamaraSecreta" not in full.content and b"comentario-privado" not in full.content
    with Image.open(io.BytesIO(full.content)) as stored:
        assert dict(stored.getexif()) == {}
    thumb = client.get(photo["thumb_url"])
    with Image.open(io.BytesIO(thumb.content)) as small:
        assert max(small.size) == 800


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_other_formats(flat, fmt):
    inspection, element = _slot(flat)
    response = flat.upload(inspection, element, image_bytes(fmt))
    assert response.status_code == 201
    assert response.json()["mime"] == f"image/{fmt.lower()}"


def test_transparent_png_keeps_alpha(flat, client):
    inspection, element = _slot(flat)
    buffer = io.BytesIO()
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(buffer, "PNG")
    photo = flat.upload(inspection, element, buffer.getvalue()).json()
    with Image.open(io.BytesIO(client.get(photo["url"]).content)) as stored:
        assert stored.mode == "RGBA"


@pytest.mark.parametrize(
    "data",
    [b"", b"no soy una imagen", b"GIF89a" + b"0" * 40, b"\xff\xd8\xff" + b"0" * 100, image_bytes("BMP")],
    ids=["vacio", "texto", "gif", "jpeg-roto", "bmp"],
)
def test_invalid_files(flat, data):
    inspection, element = _slot(flat)
    response = flat.upload(inspection, element, data)
    assert (response.status_code, response.json()["code"]) == (400, "INVALID_FILE")


def test_too_many_pixels(flat, monkeypatch):
    monkeypatch.setattr("app.services.images.MAX_PIXELS", 100)
    inspection, element = _slot(flat)
    assert flat.upload(inspection, element).json()["code"] == "INVALID_FILE"


@pytest.mark.parametrize("extra", [1, 3 * 1024 * 1024], ids=["limite+1", "cuerpo-enorme"])
def test_too_large(flat, settings, extra):
    inspection, element = _slot(flat)
    data = b"\xff\xd8\xff" + b"0" * (settings.max_upload_bytes + extra - 3)
    response = flat.upload(inspection, element, data)
    assert (response.status_code, response.json()["code"]) == (413, "FILE_TOO_LARGE")


def test_chunked_body_over_limit(client, settings):
    chunks = (b"0" * 1024 * 1024 for _ in range(settings.max_upload_mb + 3))
    response = client.post(
        "/api/public/verify/x/photo", content=chunks, headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert response.status_code == 413


def test_signed_url_tampering_is_404(flat, client, monkeypatch):
    inspection, element = _slot(flat)
    url = flat.upload(inspection, element).json()["url"]
    path = urlsplit(url).path
    for bad in (path, url[:-1] + ("0" if url[-1] != "0" else "1"), url + "%C3%B1", f"{path}?exp=abc&sig=00"):
        assert client.get(bad).status_code == 404
    monkeypatch.setattr("app.security.time.time", lambda: 4_000_000_000)
    assert client.get(url).status_code == 404


def test_remove_photo(flat, client, app):
    inspection, element = _slot(flat)
    photo = flat.upload(inspection, element).json()
    url = f"/api/inspections/{inspection}/photos/{photo['id']}"
    assert flat.landlord.delete(url).status_code == 204
    assert client.get(photo["url"]).status_code == 404
    assert flat.reload(inspection)["rooms"][0]["elements"][0]["photos"] == []
    assert list((app.state.storage.root / "photos").iterdir()) == []
    events = flat.tenant.get(f"/api/inspections/{inspection}/events").json()
    assert events[-1]["type"] == "FOTO_RETIRADA"
    assert flat.landlord.delete(url).status_code == 404


def test_storage_rejects_traversal(app, client):
    with pytest.raises(ValueError, match="no válida"):
        app.state.storage.get("../secreto.txt")
