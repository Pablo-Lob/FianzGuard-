"""Verificación pública: integridad, foto y PDF. No expone dirección, nombres ni notas."""

from __future__ import annotations

import re

from sqlalchemy import select

from app import schemas
from app.deps import Ctx
from app.domain.canonical import sha256_hex
from app.domain.chain import ProblemCode, VerifyProblem
from app.domain.verify import verify_inspection
from app.errors import not_found
from app.models import Inspection, Photo, Seal
from app.services.events import load_events, to_chain
from app.services.inspections import room_tree
from app.services.pdf import ROOT_MARKER
from app.services.sealing import photo_pairs, state_snapshot

ROOT_IN_PDF = re.compile(re.escape(ROOT_MARKER).encode() + rb"([0-9a-f]{64})")


def _inspection(ctx: Ctx, inspection_id: str) -> Inspection:
    inspection = ctx.db.get(Inspection, inspection_id)
    if inspection is None:
        raise not_found()
    return inspection


def _live_photos(ctx: Ctx, inspection_id: str) -> list[Photo]:
    query = select(Photo).where(Photo.inspection_id == inspection_id, Photo.removed.is_(False)).order_by(Photo.id)
    return list(ctx.db.scalars(query))


def verify(ctx: Ctx, inspection_id: str, qr_root: str | None) -> schemas.VerifyOut:
    inspection = _inspection(ctx, inspection_id)
    seal = ctx.db.get(Seal, inspection_id)
    records = load_events(ctx.db, inspection_id)
    photos = _live_photos(ctx, inspection_id)
    out = schemas.VerifyOut(
        inspection_id=inspection_id,
        kind=inspection.kind,
        status=inspection.status,
        result="NO_SELLADA",
        event_count=len(records),
        photo_count=len(photos),
        root_hash=None,
        sealed_at=None,
        qr_root_matches=None,
        problems=[],
        photos=[],
    )
    if seal is None:
        if inspection.status == "CERRADA":
            out.result = "MANIPULADO"
            out.problems = [schemas.VerifyProblemOut(code=ProblemCode.CHAIN_BROKEN, detail="falta el sello")]
        return out

    disk_sha = {}
    for photo in photos:
        data = ctx.storage.get(photo.storage_key)
        disk_sha[photo.id] = None if data is None else sha256_hex(data)
    tree = room_tree(ctx.db, inspection_id)
    problems: list[VerifyProblem] = verify_inspection(
        inspection_id,
        to_chain(records),
        state_snapshot(tree),
        photo_pairs(tree),
        disk_sha,
        seal.root_hash,
        seal.root_mac,
        ctx.settings.seal_key,
        qr_root,
    )
    bad = {p.photo_id for p in problems if p.photo_id}
    out.result = "MANIPULADO" if problems else "INTEGRO"
    out.root_hash = seal.root_hash
    out.sealed_at = seal.sealed_at
    if qr_root is not None:
        out.qr_root_matches = not any(p.code == ProblemCode.QR_ROOT_MISMATCH for p in problems)
    out.problems = [
        schemas.VerifyProblemOut(code=p.code, detail=p.detail, seq=p.seq, photo_id=p.photo_id) for p in problems
    ]
    out.photos = [schemas.VerifyPhotoOut(id=p.id, sha256_stored=p.sha256_stored, ok=p.id not in bad) for p in photos]
    return out


def check_photo(ctx: Ctx, inspection_id: str, data: bytes) -> schemas.PhotoCheckOut:
    _inspection(ctx, inspection_id)
    if ctx.db.get(Seal, inspection_id) is not None:
        digest = sha256_hex(data)
        photos = _live_photos(ctx, inspection_id)
        for matched_on, attribute in (("ORIGINAL", "sha256_original"), ("STORED", "sha256_stored")):
            for photo in photos:
                if getattr(photo, attribute) == digest:
                    return schemas.PhotoCheckOut(match=True, photo_id=photo.id, matched_on=matched_on)
    return schemas.PhotoCheckOut(match=False, photo_id=None, matched_on=None)


def check_pdf(ctx: Ctx, inspection_id: str, data: bytes) -> schemas.PdfCheckOut:
    """BYTES: es el fichero sellado. ROOT: solo declara la misma raíz (no prueba que el contenido sea igual)."""
    _inspection(ctx, inspection_id)
    seal = ctx.db.get(Seal, inspection_id)
    found = ROOT_IN_PDF.search(data)
    declared = found.group(1).decode() if found else None
    method = None
    if seal is not None:
        if sha256_hex(data) == seal.pdf_sha256:
            method = "BYTES"
        elif declared == seal.root_hash:
            method = "ROOT"
    return schemas.PdfCheckOut(match=method is not None, method=method, root_in_pdf=declared)
