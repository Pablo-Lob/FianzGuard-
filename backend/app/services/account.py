"""Baja de cuenta (ADR-0005): borra borradores y anonimiza lo sellado sin tocar la cadena."""

from __future__ import annotations

from sqlalchemy import delete, or_, select

from app.clock import now_ts
from app.db import begin_write
from app.deps import Ctx
from app.models import (
    AuditEvent,
    Comment,
    Element,
    Inspection,
    Invitation,
    Photo,
    Property,
    PropertyMember,
    Room,
    Seal,
    Signature,
    SignatureRequest,
    SignerPii,
    User,
)
from app.services.inspections import reset_signatures

ANONYMOUS_NAME = "Usuario eliminado"


def _delete_draft(ctx: Ctx, inspection: Inspection) -> list[str]:
    db = ctx.db
    photos = db.scalars(select(Photo).where(Photo.inspection_id == inspection.id)).all()
    signatures = db.scalars(select(Signature).where(Signature.inspection_id == inspection.id)).all()
    keys = [key for p in photos for key in (p.storage_key, p.thumb_key)]
    keys += [s.drawn_key for s in signatures if s.drawn_key]
    db.execute(delete(SignerPii).where(SignerPii.signature_id.in_([s.id for s in signatures])))
    for model in (Signature, Comment, Photo, AuditEvent):
        db.execute(delete(model).where(model.inspection_id == inspection.id))
    room_ids = select(Room.id).where(Room.inspection_id == inspection.id)
    db.execute(delete(Element).where(Element.room_id.in_(room_ids)))
    db.execute(delete(Room).where(Room.inspection_id == inspection.id))
    db.delete(inspection)
    db.flush()
    return keys


def _anonymize_sealed(ctx: Ctx, inspection: Inspection, user_id: str) -> list[str]:
    """Quita nombre, nonce, firma dibujada y el PDF guardado (contiene nombres)."""
    db = ctx.db
    keys = []
    query = select(Signature).where(Signature.inspection_id == inspection.id, Signature.user_id == user_id)
    for signature in db.scalars(query).all():
        db.execute(delete(SignerPii).where(SignerPii.signature_id == signature.id))
        if signature.drawn_key:
            keys.append(signature.drawn_key)
            signature.drawn_key = None
    external = db.scalars(select(SignatureRequest).where(SignatureRequest.inspection_id == inspection.id)).first()
    if external and external.signed_pdf_key:  # el PDF firmado contiene los nombres
        keys.append(external.signed_pdf_key)
        external.signed_pdf_key = None
    if external and external.status not in ("FIRMADA", "CANCELADA"):
        # no hay revocación en el motor: aquí se corta el seguimiento y nunca se guardará un PDF firmado
        external.status = "CANCELADA"
        external.external_token = None
        external.last_error = None
    seal = db.get(Seal, inspection.id)
    if seal and seal.pdf_key:
        keys.append(seal.pdf_key)
        seal.pdf_key = None
    return keys


def _only_by(ctx: Ctx, inspection: Inspection, user_id: str) -> bool:
    """Si la otra parte ha aportado algo (un solo evento), el borrador también es suyo."""
    query = select(AuditEvent.id).where(AuditEvent.inspection_id == inspection.id, AuditEvent.actor_id != user_id)
    return ctx.db.scalars(query.limit(1)).first() is None


def _leave_property(ctx: Ctx, member: PropertyMember, user_id: str) -> list[str]:
    db = ctx.db
    property_id = member.property_id
    inspections = db.scalars(select(Inspection).where(Inspection.property_id == property_id)).all()
    has_sealed = any(i.status == "CERRADA" for i in inspections)
    files: list[str] = []
    drafts_kept: list[Inspection] = []
    # "SALIDA" > "ENTRADA": la salida referencia a la entrada y se borra primero
    for inspection in sorted(inspections, key=lambda i: i.kind, reverse=True):
        if inspection.status == "CERRADA":
            files += _anonymize_sealed(ctx, inspection, user_id)
        elif _only_by(ctx, inspection, user_id):
            files += _delete_draft(ctx, inspection)
        else:
            # las firmas eran sobre un borrador compartido con quien se va: se anulan
            signed = inspection.status != "BORRADOR"
            files += reset_signatures(ctx, inspection, user_id)
            inspection.version += signed
            drafts_kept.append(inspection)
    if has_sealed:
        return files  # la otra parte conserva el acceso a lo sellado
    db.delete(member)
    db.flush()
    others = db.scalars(select(PropertyMember).where(PropertyMember.property_id == property_id)).first()
    if others is None:  # nadie podría volver a verla: se borra entera
        for inspection in drafts_kept:
            files += _delete_draft(ctx, inspection)
        db.execute(delete(Invitation).where(Invitation.property_id == property_id))
        db.delete(db.get(Property, property_id))
        db.flush()
    return files


def _lock_properties(ctx: Ctx, property_ids: list[str]) -> None:
    """SELECT ... FOR UPDATE de las viviendas y sus inspecciones antes de decidir qué borradores se borran.

    Mismo orden que el resto de operaciones (create_inspection bloquea Property; lock_for_write, Inspection) y
    estable dentro de cada tabla (por id) para evitar interbloqueos. SQLite ya serializa con BEGIN IMMEDIATE y
    omite el FOR UPDATE.
    """
    if not property_ids:
        return
    properties = select(Property).where(Property.id.in_(property_ids)).order_by(Property.id).with_for_update()
    ctx.db.execute(properties).all()
    inspections = (
        select(Inspection).where(Inspection.property_id.in_(property_ids)).order_by(Inspection.id).with_for_update()
    )
    ctx.db.execute(inspections).all()


def delete_account(ctx: Ctx, user_id: str) -> None:
    db = ctx.db
    begin_write(db)
    files: list[str] = []
    members = db.scalars(select(PropertyMember).where(PropertyMember.user_id == user_id)).all()
    _lock_properties(ctx, sorted(member.property_id for member in members))
    for member in members:
        files += _leave_property(ctx, member, user_id)
    pending = or_(Invitation.created_by == user_id, Invitation.used_by == user_id)
    db.execute(delete(Invitation).where(pending, Invitation.used_at.is_(None)))
    user = db.get(User, user_id)
    user.email = f"anon-{user.id}@anon.invalid"
    user.password_hash = ""
    user.display_name = ANONYMOUS_NAME
    user.anonymized_at = now_ts()
    db.commit()
    for key in files:
        ctx.storage.delete(key)
