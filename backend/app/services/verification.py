"""Verificación pública: integridad, foto y PDF. No expone dirección, nombres ni notas."""

from __future__ import annotations

import logging
import re

from sqlalchemy import select

from app import schemas
from app.deps import Ctx
from app.domain.canonical import CanonicalError, sha256_hex
from app.domain.chain import EventType, ProblemCode, VerifyProblem, verify_chain
from app.domain.seal import root_hash, verify_seal_mac
from app.domain.verify import PHOTO_FIELDS, is_photo_added, live_photos, verify_inspection
from app.errors import not_found
from app.models import AuditEvent, Comment, Inspection, Photo, Property, Seal, Signature, SignerPii, User
from app.services.events import load_events, to_chain
from app.services.inspections import room_tree
from app.services.pdf import ROOT_MARKER
from app.services.sealing import photo_pairs, sealed_data, state_snapshot

logger = logging.getLogger(__name__)

ROOT_IN_PDF = re.compile(re.escape(ROOT_MARKER).encode() + rb"([0-9a-f]{64})")


def _inspection(ctx: Ctx, inspection_id: str) -> Inspection:
    inspection = ctx.db.get(Inspection, inspection_id)
    if inspection is None:
        raise not_found()
    return inspection


def _live_photos(ctx: Ctx, inspection_id: str) -> list[Photo]:
    query = select(Photo).where(Photo.inspection_id == inspection_id, Photo.removed.is_(False)).order_by(Photo.id)
    return list(ctx.db.scalars(query))


def _records(ctx: Ctx, inspection: Inspection, photos: list[Photo]) -> dict:
    """Filas que se muestran y no entran en el state_digest, para contrastarlas con la cadena."""
    comments = ctx.db.scalars(select(Comment).where(Comment.inspection_id == inspection.id))
    signatures = (
        select(Signature, SignerPii.full_name, SignerPii.nonce, User.anonymized_at)
        .join(User, User.id == Signature.user_id)
        .outerjoin(SignerPii, SignerPii.signature_id == Signature.id)
        .where(Signature.inspection_id == inspection.id)
    )
    return {
        "property_id": inspection.property_id,
        "kind": inspection.kind,
        "photos": [
            {
                "photo_id": p.id,
                **{f: getattr(p, f) for f in PHOTO_FIELDS},
                "created_at": p.created_at,
                "uploaded_by": p.uploaded_by,
            }
            for p in photos
        ],
        "comments": [
            {
                "comment_id": c.id,
                "element_id": c.element_id,
                "user_id": c.user_id,
                "text": c.text,
                "created_at": c.created_at,
            }
            for c in comments
        ],
        "signatures": [
            {
                "role": s.role,
                "user_id": s.user_id,
                "signed_at": s.signed_at,
                "name_commit": s.name_commit,
                "full_name": full_name,
                "nonce": nonce,
                "anonymized": anonymized_at is not None,
            }
            for s, full_name, nonce, anonymized_at in ctx.db.execute(signatures)
        ],
    }


def _sealed(ctx: Ctx, inspection: Inspection, seal: Seal) -> dict:
    return sealed_data(ctx.db.get(Property, inspection.property_id), seal.pdf_sha256, seal.sealed_at)


def _authentic_chain(ctx: Ctx, inspection: Inspection, seal: Seal) -> list[dict] | None:
    """La cadena, solo si es íntegra, da la raíz del sello y el HMAC cubre los datos actuales."""
    chain = to_chain(load_events(ctx.db, inspection.id))
    if not chain or verify_chain(inspection.id, chain):
        return None
    try:
        root = root_hash(inspection.id, len(chain), chain[-1]["hash"], live_photos(chain))
        sealed = _sealed(ctx, inspection, seal)
        valid = root == seal.root_hash and verify_seal_mac(ctx.settings.seal_key, root, sealed, seal.root_mac)
    except CanonicalError:
        logger.warning("Sello de %s no verificable", inspection.id, exc_info=True)
        return None
    return chain if valid else None


def _disk_sha(ctx: Ctx, photo: Photo) -> str | None:
    """SHA-256 del fichero de la foto; una clave inválida o un error de E/S cuentan como fichero ausente."""
    try:
        data = ctx.storage.get(photo.storage_key)
    except (ValueError, OSError):
        logger.warning("No se puede leer la foto %s del almacenamiento", photo.id, exc_info=True)
        return None
    return None if data is None else sha256_hex(data)


def _has_closing_event(ctx: Ctx, inspection_id: str) -> bool:
    query = select(AuditEvent.id).where(AuditEvent.inspection_id == inspection_id, AuditEvent.type == EventType.CERRADA)
    return ctx.db.scalars(query.limit(1)).first() is not None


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
        if inspection.status == "CERRADA" or _has_closing_event(ctx, inspection_id):
            out.result = "MANIPULADO"
            out.problems = [schemas.VerifyProblemOut(code=ProblemCode.CHAIN_BROKEN, detail="falta el sello")]
        return out

    disk_sha = {photo.id: _disk_sha(ctx, photo) for photo in photos}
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
        sealed=_sealed(ctx, inspection, seal),
        records=_records(ctx, inspection, photos),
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
    """Solo confirma si el hash coincide en la tabla y en la cadena sellada."""
    inspection = _inspection(ctx, inspection_id)
    seal = ctx.db.get(Seal, inspection_id)
    chain = None if seal is None else _authentic_chain(ctx, inspection, seal)
    if chain is not None:
        digest = sha256_hex(data)
        added = {e["data"]["photo_id"]: e["data"] for e in chain if is_photo_added(e)}
        photos = _live_photos(ctx, inspection_id)
        for matched_on, attribute in (("ORIGINAL", "sha256_original"), ("STORED", "sha256_stored")):
            for photo in photos:
                if getattr(photo, attribute) == digest == added.get(photo.id, {}).get(attribute):
                    return schemas.PhotoCheckOut(match=True, photo_id=photo.id, matched_on=matched_on)
    return schemas.PhotoCheckOut(match=False, photo_id=None, matched_on=None)


def check_pdf(ctx: Ctx, inspection_id: str, data: bytes) -> schemas.PdfCheckOut:
    """BYTES: es el fichero sellado. ROOT: solo declara la misma raíz (no prueba que el contenido sea igual)."""
    inspection = _inspection(ctx, inspection_id)
    seal = ctx.db.get(Seal, inspection_id)
    found = ROOT_IN_PDF.search(data)
    declared = found.group(1).decode() if found else None
    method = None
    if seal is not None and _authentic_chain(ctx, inspection, seal) is not None:
        if sha256_hex(data) == seal.pdf_sha256:
            method = "BYTES"
        elif declared == seal.root_hash:
            method = "ROOT"
    return schemas.PdfCheckOut(match=method is not None, method=method, root_in_pdf=declared)
