"""Inspección: elementos, fotos, comentarios, firmas, cierre, eventos y comparativa."""

from __future__ import annotations

import base64
import binascii
import secrets

from fastapi import APIRouter, Response
from sqlalchemy import select

from app import schemas
from app.clock import now_ts
from app.deps import Context, Ctx, CurrentUser, Upload
from app.domain.canonical import sha256_hex
from app.domain.chain import EventType
from app.domain.seal import name_commit
from app.errors import invalid_state, not_found, validation
from app.models import Comment, Photo, Signature, SignerPii, new_id
from app.services import inspections as service
from app.services.comparison import compare
from app.services.events import append_event, event_data, load_events
from app.services.images import SIGNATURE_MAX_SIZE, process_image, sniff
from app.services.sealing import seal_inspection
from app.storage import new_key

router = APIRouter(prefix="/inspections/{inspection_id}")


def _delete_files(ctx: Ctx, keys: list[str]) -> None:
    for key in keys:
        ctx.storage.delete(key)


def _put_files(ctx: Ctx, files: dict[str, bytes]) -> None:
    """Escribe los ficheros; si uno falla, borra los ya escritos (y el parcial) antes de propagar el error."""
    for key, data in files.items():
        try:
            ctx.storage.put(key, data)
        except BaseException:
            _delete_files(ctx, list(files))
            raise


def _commit_with_files(ctx: Ctx, written: list[str]) -> None:
    """Si la base de datos falla, no quedan ficheros huérfanos."""
    committed = False
    try:
        ctx.db.commit()
        committed = True
    finally:
        if not committed:
            _delete_files(ctx, written)


@router.get("")
def get_inspection(inspection_id: str, ctx: Context, user: CurrentUser) -> schemas.InspectionDetail:
    inspection, role = service.access(ctx.db, inspection_id, user.id)
    return service.detail(ctx, inspection, role)


@router.patch("/elements/{element_id}")
def update_element(
    inspection_id: str, element_id: str, body: schemas.ElementPatch, ctx: Context, user: CurrentUser
) -> schemas.ElementOut:
    user_id = user.id
    inspection, _ = service.lock_for_write(ctx, inspection_id, user)
    element = service.element_of(ctx.db, inspection_id, element_id)
    if body.version != inspection.version:
        raise service.version_conflict()
    stale = service.reset_signatures(ctx, inspection, user_id)
    record = append_event(
        ctx.db,
        inspection_id,
        EventType.ELEMENTO_ACTUALIZADO,
        user_id,
        {"element_id": element_id, "status": body.status, "note": body.note},
    )
    element.status, element.note, element.updated_at = body.status, body.note, record.occurred_at
    inspection.version += 1
    ctx.db.commit()
    _delete_files(ctx, stale)
    photos = ctx.db.scalars(
        select(Photo)
        .where(Photo.element_id == element_id, Photo.removed.is_(False))
        .order_by(Photo.created_at, Photo.id)
    ).all()
    return service.element_out(ctx, element, photos)


@router.post("/elements/{element_id}/photos", status_code=201)
def upload_photo(
    inspection_id: str, element_id: str, data: Upload, ctx: Context, user: CurrentUser
) -> schemas.PhotoOut:
    user_id = user.id
    service.access(ctx.db, inspection_id, user_id)  # antes de gastar CPU: 404 a quien no es miembro
    image = process_image(data)

    inspection, _ = service.lock_for_write(ctx, inspection_id, user)
    service.element_of(ctx.db, inspection_id, element_id)
    photo = Photo(
        id=new_id(),
        inspection_id=inspection_id,
        element_id=element_id,
        storage_key=new_key("photos", image.extension),
        thumb_key=new_key("thumbs", "jpg"),
        mime=image.mime,
        size_bytes=len(image.data),
        width=image.width,
        height=image.height,
        sha256_original=sha256_hex(data),
        sha256_stored=sha256_hex(image.data),
        created_at=now_ts(),
        uploaded_by=user_id,
    )
    stale = service.reset_signatures(ctx, inspection, user_id)
    record = append_event(
        ctx.db,
        inspection_id,
        EventType.FOTO_ANADIDA,
        user_id,
        {
            "photo_id": photo.id,
            "element_id": element_id,
            "sha256_original": photo.sha256_original,
            "sha256_stored": photo.sha256_stored,
            "width": photo.width,
            "height": photo.height,
            "size_bytes": photo.size_bytes,
            "mime": photo.mime,
        },
    )
    photo.created_at = record.occurred_at  # la verificación exige que coincida con el "at" del evento
    ctx.db.add(photo)
    inspection.version += 1
    _put_files(ctx, {photo.storage_key: image.data, photo.thumb_key: image.thumb})
    _commit_with_files(ctx, [photo.storage_key, photo.thumb_key])
    _delete_files(ctx, stale)
    return service.photo_out(ctx, photo)


@router.delete("/photos/{photo_id}", status_code=204)
def remove_photo(inspection_id: str, photo_id: str, ctx: Context, user: CurrentUser) -> Response:
    user_id = user.id
    inspection, _ = service.lock_for_write(ctx, inspection_id, user)
    photo = ctx.db.get(Photo, photo_id)
    if photo is None or photo.inspection_id != inspection_id or photo.removed:
        raise not_found()
    stale = service.reset_signatures(ctx, inspection, user_id)
    append_event(ctx.db, inspection_id, EventType.FOTO_RETIRADA, user_id, {"photo_id": photo_id})
    photo.removed = True
    inspection.version += 1
    files = [photo.storage_key, photo.thumb_key, *stale]
    ctx.db.commit()
    _delete_files(ctx, files)
    return Response(status_code=204)


@router.post("/comments", status_code=201)
def add_comment(inspection_id: str, body: schemas.CommentIn, ctx: Context, user: CurrentUser) -> schemas.CommentOut:
    user_id = user.id
    _, role = service.lock_for_write(ctx, inspection_id, user)
    if body.element_id is not None:
        service.element_of(ctx.db, inspection_id, body.element_id)
    comment_id = new_id()
    record = append_event(
        ctx.db,
        inspection_id,
        EventType.COMENTARIO_ANADIDO,
        user_id,
        {"comment_id": comment_id, "element_id": body.element_id, "text": body.text},
    )
    ctx.db.add(
        Comment(
            id=comment_id,
            inspection_id=inspection_id,
            element_id=body.element_id,
            user_id=user_id,
            text=body.text,
            created_at=record.occurred_at,
        )
    )
    ctx.db.commit()
    return schemas.CommentOut(
        id=comment_id, element_id=body.element_id, author_role=role, text=body.text, created_at=record.occurred_at
    )


def _drawn_signature(encoded: str) -> bytes:
    raw = encoded.removeprefix("data:image/png;base64,")
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise validation("drawn_png_base64", "Base64 no válido.") from exc
    if sniff(data) != "PNG":
        raise validation("drawn_png_base64", "La firma dibujada debe ser un PNG.")
    return process_image(data, SIGNATURE_MAX_SIZE).data


@router.post("/sign")
def sign(inspection_id: str, body: schemas.SignIn, ctx: Context, user: CurrentUser) -> schemas.InspectionDetail:
    user_id = user.id
    if body.accept is not True:
        raise validation("accept", "Debes aceptar el contenido para firmar.")
    service.access(ctx.db, inspection_id, user_id)
    drawn = _drawn_signature(body.drawn_png_base64) if body.drawn_png_base64 else None

    inspection, role = service.lock_for_write(ctx, inspection_id, user)
    if body.version != inspection.version:
        raise service.version_conflict()  # no se firma contenido que no se ha visto
    if service.NEXT_SIGNER.get(inspection.status) != role:
        raise invalid_state("No es tu turno de firma.")
    nonce = secrets.token_hex(16)
    commit = name_commit(nonce, body.full_name)
    record = append_event(
        ctx.db,
        inspection_id,
        EventType.FIRMADA,
        user_id,
        {
            "role": role,
            "name_commit": commit,
            "accepted": True,
            "drawn_sha256": sha256_hex(drawn) if drawn else None,
        },
    )
    signature = Signature(
        id=new_id(),
        inspection_id=inspection_id,
        user_id=user_id,
        role=role,
        signed_at=record.occurred_at,
        event_seq=record.seq,
        name_commit=commit,
        drawn_key=new_key("signatures", "png") if drawn else None,
    )
    ctx.db.add(signature)
    ctx.db.flush()
    ctx.db.add(SignerPii(signature_id=signature.id, full_name=body.full_name, nonce=nonce))
    inspection.status = "FIRMADA_INQUILINO" if role == "INQUILINO" else "FIRMADA_AMBOS"
    inspection.version += 1
    written = [signature.drawn_key] if drawn else []
    if drawn:
        _put_files(ctx, {signature.drawn_key: drawn})
    _commit_with_files(ctx, written)
    return service.detail(ctx, inspection, role)


@router.post("/close")
def close(
    inspection_id: str, ctx: Context, user: CurrentUser, without_internal_signatures: bool = False
) -> schemas.SealOut:
    user_id = user.id
    inspection, _ = service.lock_for_write(ctx, inspection_id, user)
    # con el motor externo activo la firma llega después, sobre el informe sellado; hay que pedirlo expresamente
    unsigned_close = ctx.settings.swh_enabled and without_internal_signatures and inspection.status == "BORRADOR"
    if inspection.status != "FIRMADA_AMBOS" and not unsigned_close:
        raise invalid_state("Para cerrar faltan firmas.")
    inspection.version += 1
    seal, pdf_key = seal_inspection(ctx, inspection, user_id)
    _commit_with_files(ctx, [pdf_key])
    return service.seal_out(ctx, seal)


@router.get("/events")
def list_events(inspection_id: str, ctx: Context, user: CurrentUser) -> list[schemas.EventOut]:
    inspection, _ = service.access(ctx.db, inspection_id, user.id)
    roles = service.roles_of(ctx.db, inspection.property_id)
    return [
        schemas.EventOut(
            seq=record.seq,
            type=record.type,
            actor_role=roles.get(record.actor_id),
            at=record.occurred_at,
            data=event_data(record),
            prev_hash=record.prev_hash,
            hash=record.hash,
        )
        for record in load_events(ctx.db, inspection_id)
    ]


@router.get("/comparison")
def comparison(inspection_id: str, ctx: Context, user: CurrentUser) -> schemas.ComparisonOut:
    inspection, _ = service.access(ctx.db, inspection_id, user.id)
    return compare(ctx, inspection)
