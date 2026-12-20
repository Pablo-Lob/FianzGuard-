"""Imágenes y PDF mediante URL firmada (ADR-0008)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Response

from app.deps import Context
from app.errors import not_found
from app.models import Inspection, Photo, Seal
from app.security import check_url
from app.services.sealing import build_report

router = APIRouter(prefix="/files")

PRIVATE_HEADERS = {"Cache-Control": "private, max-age=600"}


@router.get("/photos/{photo_id}", response_class=Response)
def photo_file(
    photo_id: str, ctx: Context, variant: Literal["thumb", "full"] = "full", exp: str = "", sig: str = ""
) -> Response:
    check_url(ctx.settings.url_signing_key, f"/api/files/photos/{photo_id}", exp, sig)
    photo = ctx.db.get(Photo, photo_id)
    if photo is None or photo.removed:
        raise not_found()
    thumb = variant == "thumb"
    data = ctx.storage.get(photo.thumb_key if thumb else photo.storage_key)
    if data is None:
        raise not_found()
    return Response(data, media_type="image/jpeg" if thumb else photo.mime, headers=PRIVATE_HEADERS)


@router.get("/reports/{inspection_id}.pdf", response_class=Response)
def report_file(inspection_id: str, ctx: Context, exp: str = "", sig: str = "") -> Response:
    check_url(ctx.settings.url_signing_key, f"/api/files/reports/{inspection_id}.pdf", exp, sig)
    inspection = ctx.db.get(Inspection, inspection_id)
    if inspection is None:
        raise not_found()
    seal = ctx.db.get(Seal, inspection_id)
    if seal is None:
        data = build_report(ctx, inspection)
    else:
        data = ctx.storage.get(seal.pdf_key) if seal.pdf_key else None
        if data is None:  # anonimizado: se regenera sin nombres, con la misma raíz
            data = build_report(ctx, inspection, (seal.root_hash, seal.sealed_at))
    headers = {**PRIVATE_HEADERS, "Content-Disposition": f'inline; filename="fianzaguard-{inspection_id}.pdf"'}
    return Response(data, media_type="application/pdf", headers=headers)
