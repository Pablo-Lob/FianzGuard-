"""Medición real por HTTP contra un uvicorn local: foto de 5 MB (< 2 s) y PDF de 40 fotos (< 10 s).

Uso, desde backend/:  python perf/measure.py
"""

from __future__ import annotations

import io
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from PIL import Image

BACKEND = Path(__file__).resolve().parent.parent
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
TARGET_BYTES = int(5.8 * 1024 * 1024)
UPLOAD_LIMIT_S, PDF_LIMIT_S = 2.0, 10.0


def noisy_jpeg() -> bytes:
    """JPEG de unos 5 MB con ruido (peor caso para comprimir)."""
    width, height = 3200, 2400
    noise = Image.frombytes("RGB", (width, height), os.urandom(width * height * 3))
    base = Image.new("RGB", (width, height), (128, 110, 90))
    best = b""
    low, high = 0.0, 1.0
    for _ in range(12):
        alpha = (low + high) / 2
        buffer = io.BytesIO()
        Image.blend(base, noise, alpha).save(buffer, "JPEG", quality=92)
        best = buffer.getvalue()
        if len(best) < TARGET_BYTES:
            low = alpha
        else:
            high = alpha
    return best


def variants(source: bytes, count: int) -> list[bytes]:
    """Fotos distintas entre sí: si fueran iguales, ReportLab incrustaría una sola en el PDF."""
    photos = []
    with Image.open(io.BytesIO(source)) as image:
        for index in range(count):
            copy = image.copy()
            copy.paste((index * 6, 255 - index * 6, 128), (0, 0, 400 + index * 20, 400))
            buffer = io.BytesIO()
            copy.save(buffer, "JPEG", quality=92)
            photos.append(buffer.getvalue())
    return photos


def wait_until_up(client: httpx.Client, server: subprocess.Popen) -> None:
    for _ in range(100):
        if server.poll() is not None:
            raise RuntimeError("uvicorn ha terminado al arrancar")
        try:
            client.get("/api/health").raise_for_status()
            return
        except httpx.ConnectError:
            time.sleep(0.1)
    raise RuntimeError("uvicorn no responde")


def timed(call) -> tuple[float, httpx.Response]:
    start = time.perf_counter()
    response = call()
    elapsed = time.perf_counter() - start
    response.raise_for_status()
    return elapsed, response


def register(client: httpx.Client, email: str) -> dict:
    body = {"email": email, "password": "Medicion-Segura-1", "display_name": email.split("@")[0]}
    token = client.post("/api/auth/register", json=body).raise_for_status().json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def run(client: httpx.Client) -> bool:
    tenant = register(client, "inquilina@perf.example")
    landlord = register(client, "casero@perf.example")
    flat = (
        client.post(
            "/api/properties",
            headers=tenant,
            json={
                "address": "Calle Medida 1",
                "reference": "Rendimiento",
                "contract_start": "2026-09-01",
                "deposit_cents": 90000,
                "role": "INQUILINO",
            },
        )
        .raise_for_status()
        .json()
    )
    token = client.post(f"/api/properties/{flat['id']}/invitations", headers=tenant).raise_for_status().json()["token"]
    client.post(f"/api/invitations/{token}/accept", headers=landlord).raise_for_status()
    inspection = (
        client.post(
            f"/api/properties/{flat['id']}/inspections",
            headers=tenant,
            json={"kind": "ENTRADA", "template_key": "piso_estandar"},
        )
        .raise_for_status()
        .json()
    )
    base = f"/api/inspections/{inspection['id']}"
    elements = [element["id"] for room in inspection["rooms"] for element in room["elements"]]

    photos = variants(noisy_jpeg(), 40)
    uploads = []
    for index, photo in enumerate(photos):
        url = f"{base}/elements/{elements[index % len(elements)]}/photos"
        elapsed, _ = timed(lambda u=url, p=photo: client.post(u, headers=tenant, files={"file": ("f.jpg", p)}))
        uploads.append(elapsed)

    detail = client.get(base, headers=tenant).raise_for_status().json()
    draft_s, draft = timed(lambda: client.get(detail["report_url"]))
    for headers, name in ((tenant, "Inquilina"), (landlord, "Casero")):
        version = client.get(base, headers=headers).json()["version"]
        body = {"full_name": name, "accept": True, "version": version}
        client.post(f"{base}/sign", headers=headers, json=body).raise_for_status()
    close_s, _ = timed(lambda: client.post(f"{base}/close", headers=tenant))
    verify_s, verify = timed(lambda: client.get(f"/api/public/verify/{inspection['id']}"))

    print(
        f"Fotos de {min(map(len, photos)) / 2**20:.2f}-{max(map(len, photos)) / 2**20:.2f} MB "
        f"({len(uploads)} subidas): "
        f"mediana {statistics.median(uploads):.3f} s, máximo {max(uploads):.3f} s (límite {UPLOAD_LIMIT_S} s)"
    )
    print(f"PDF borrador con 40 fotos: {draft_s:.3f} s, {len(draft.content) / 1024 / 1024:.2f} MB")
    print(f"Cierre (sello + PDF con 40 fotos): {close_s:.3f} s (límite {PDF_LIMIT_S} s)")
    print(f"Verificación pública con 40 fotos: {verify_s:.3f} s -> {verify.json()['result']}")
    return (
        max(uploads) < UPLOAD_LIMIT_S and max(draft_s, close_s) < PDF_LIMIT_S and verify.json()["result"] == "INTEGRO"
    )


def main() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = os.environ | {
            "FG_ENV": "test",
            "FG_DATABASE_URL": f"sqlite:///{Path(folder, 'perf.db').as_posix()}",
            "FG_STORAGE_DIR": str(Path(folder, "uploads")),
        }
        command = [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"]
        server = subprocess.Popen(command, cwd=BACKEND, env=env)  # noqa: S603
        try:
            with httpx.Client(base_url=BASE, timeout=60) as client:
                wait_until_up(client, server)
                passed = run(client)
        finally:
            server.terminate()
            server.wait(timeout=10)
    print("OK" if passed else "FUERA DE LÍMITES")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
