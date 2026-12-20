"""Acceso con aislamiento, creación, DTO y bloqueo de inspecciones."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import schemas
from app.clock import now_ts
from app.db import begin_write
from app.deps import Ctx
from app.domain.chain import EventType
from app.errors import ApiError, invalid_state, not_found, sealed, validation
from app.models import (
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
    SignerPii,
    User,
    new_id,
)
from app.security import sign_url
from app.services.events import append_event, event_data, load_events

ANONYMOUS_SIGNER = "Firmante anonimizado"
NEXT_SIGNER = {"BORRADOR": "INQUILINO", "FIRMADA_INQUILINO": "CASERO"}


@dataclass(slots=True)
class RoomTree:
    room: Room
    elements: list[Element]
    photos: dict[str, list[Photo]] = field(default_factory=dict)  # element_id -> fotos vigentes


def membership(db: Session, property_id: str, user_id: str) -> PropertyMember:
    """404 si la vivienda no existe o el usuario no es miembro (nunca 403)."""
    member = db.get(PropertyMember, (property_id, user_id))
    if member is None:
        raise not_found()
    return member


def access(db: Session, inspection_id: str, user_id: str, *, for_update: bool = False) -> tuple[Inspection, str]:
    inspection = db.get(Inspection, inspection_id, with_for_update=for_update)
    if inspection is None:
        raise not_found()
    return inspection, membership(db, inspection.property_id, user_id).role


def lock_for_write(ctx: Ctx, inspection_id: str, user: User) -> tuple[Inspection, str]:
    """Abre la transacción de escritura, bloquea la fila y rechaza lo sellado."""
    user_id = user.id
    begin_write(ctx.db)
    inspection, role = access(ctx.db, inspection_id, user_id, for_update=True)
    if inspection.status == "CERRADA":
        raise sealed()
    return inspection, role


def version_conflict() -> ApiError:
    return ApiError(409, "VERSION_CONFLICT", "La inspección ha cambiado. Recarga antes de guardar.")


def element_of(db: Session, inspection_id: str, element_id: str) -> Element:
    query = select(Element).join(Room).where(Element.id == element_id, Room.inspection_id == inspection_id)
    element = db.scalars(query).first()
    if element is None:
        raise not_found()
    return element


def room_tree(db: Session, inspection_id: str) -> list[RoomTree]:
    rooms = db.scalars(select(Room).where(Room.inspection_id == inspection_id).order_by(Room.position)).all()
    elements = db.scalars(
        select(Element).join(Room).where(Room.inspection_id == inspection_id).order_by(Element.position)
    ).all()
    photos = db.scalars(
        select(Photo)
        .where(Photo.inspection_id == inspection_id, Photo.removed.is_(False))
        .order_by(Photo.created_at, Photo.id)
    ).all()
    by_element: dict[str, list[Photo]] = {}
    for photo in photos:
        by_element.setdefault(photo.element_id, []).append(photo)
    return [RoomTree(room, [e for e in elements if e.room_id == room.id], by_element) for room in rooms]


def progress_of(tree: list[RoomTree]) -> schemas.Progress:
    elements = [element for node in tree for element in node.elements]
    return schemas.Progress(done=sum(e.status is not None for e in elements), total=len(elements))


def photo_out(ctx: Ctx, photo: Photo) -> schemas.PhotoOut:
    path = f"/api/files/photos/{photo.id}"
    key = ctx.settings.url_signing_key
    return schemas.PhotoOut(
        id=photo.id,
        element_id=photo.element_id,
        url=sign_url(key, path, variant="full"),
        thumb_url=sign_url(key, path, variant="thumb"),
        sha256_original=photo.sha256_original,
        sha256_stored=photo.sha256_stored,
        width=photo.width,
        height=photo.height,
        size_bytes=photo.size_bytes,
        mime=photo.mime,
        created_at=photo.created_at,
    )


def element_out(ctx: Ctx, element: Element, photos: list[Photo]) -> schemas.ElementOut:
    return schemas.ElementOut(
        id=element.id,
        name=element.name,
        position=element.position,
        status=element.status,
        note=element.note,
        photos=[photo_out(ctx, photo) for photo in photos],
    )


def signatures_of(db: Session, inspection_id: str) -> list[tuple[Signature, str]]:
    """Firmas con el nombre a mostrar, en orden de firma."""
    query = (
        select(Signature, SignerPii.full_name)
        .outerjoin(SignerPii, SignerPii.signature_id == Signature.id)
        .where(Signature.inspection_id == inspection_id)
        .order_by(Signature.event_seq)
    )
    return [(signature, name or ANONYMOUS_SIGNER) for signature, name in db.execute(query)]


def roles_of(db: Session, property_id: str) -> dict[str, str]:
    """Papel de cada usuario, incluidos quienes se dieron de baja (según las invitaciones usadas)."""
    roles: dict[str, str] = {}
    query = select(Invitation).where(Invitation.property_id == property_id, Invitation.used_by.is_not(None))
    for invitation in db.scalars(query):
        roles[invitation.created_by] = "CASERO" if invitation.role == "INQUILINO" else "INQUILINO"
        roles[invitation.used_by] = invitation.role
    members = select(PropertyMember).where(PropertyMember.property_id == property_id)
    roles.update({m.user_id: m.role for m in db.scalars(members)})
    return roles


def comments_of(db: Session, inspection: Inspection) -> list[schemas.CommentOut]:
    roles = roles_of(db, inspection.property_id)
    query = select(Comment).where(Comment.inspection_id == inspection.id).order_by(Comment.created_at, Comment.id)
    return [
        schemas.CommentOut(
            id=c.id, element_id=c.element_id, author_role=roles[c.user_id], text=c.text, created_at=c.created_at
        )
        for c in db.scalars(query)
    ]


def verify_url(public_base_url: str, inspection_id: str, root: str) -> str:
    return f"{public_base_url.rstrip('/')}/#/verify/{inspection_id}?r={root}"


def seal_out(ctx: Ctx, seal: Seal) -> schemas.SealOut:
    return schemas.SealOut(
        root_hash=seal.root_hash,
        root_mac=seal.root_mac,
        event_count=seal.event_count,
        photo_count=seal.photo_count,
        sealed_at=seal.sealed_at,
        verify_url=verify_url(ctx.settings.public_base_url, seal.inspection_id, seal.root_hash),
        pdf_sha256=seal.pdf_sha256,
    )


def detail(ctx: Ctx, inspection: Inspection, role: str) -> schemas.InspectionDetail:
    db = ctx.db
    tree = room_tree(db, inspection.id)
    seal = db.get(Seal, inspection.id)
    return schemas.InspectionDetail(
        id=inspection.id,
        property_id=inspection.property_id,
        kind=inspection.kind,
        status=inspection.status,
        based_on=inspection.based_on_id,
        version=inspection.version,
        progress=progress_of(tree),
        rooms=[
            schemas.RoomOut(
                id=node.room.id,
                name=node.room.name,
                position=node.room.position,
                template_key=node.room.template_key,
                elements=[element_out(ctx, e, node.photos.get(e.id, [])) for e in node.elements],
            )
            for node in tree
        ],
        signatures=[
            schemas.SignatureOut(role=s.role, display_name=name, signed_at=s.signed_at)
            for s, name in signatures_of(db, inspection.id)
        ],
        comments=comments_of(db, inspection),
        seal=seal_out(ctx, seal) if seal else None,
        report_url=sign_url(ctx.settings.url_signing_key, f"/api/files/reports/{inspection.id}.pdf"),
        my_role=role,
        next_signer=NEXT_SIGNER.get(inspection.status),
    )


def rooms_from_template(templates: dict, template_key: str) -> list[dict]:
    template = next((t for t in templates["templates"] if t["key"] == template_key), None)
    if template is None:
        raise validation("template_key", "Plantilla desconocida.")
    counters: dict[str, int] = {}
    rooms = []
    for position, room_key in enumerate(template["rooms"], start=1):
        room_type = templates["room_types"][room_key]
        counters[room_key] = counters.get(room_key, 0) + 1
        suffix = f" {counters[room_key]}" if room_type.get("numbered") else ""
        rooms.append(
            {
                "template_key": room_key,
                "name": room_type["name"]["es"] + suffix,
                "position": position,
                "elements": [
                    {"name": element["name"]["es"], "position": index}
                    for index, element in enumerate(room_type["elements"], start=1)
                ],
            }
        )
    return rooms


def _entry_structure(db: Session, entry: Inspection) -> tuple[str, list[dict]]:
    template_key = event_data(load_events(db, entry.id)[0])["template_key"]
    rooms = [
        {
            "template_key": node.room.template_key,
            "name": node.room.name,
            "position": node.room.position,
            "elements": [{"name": e.name, "position": e.position} for e in node.elements],
        }
        for node in room_tree(db, entry.id)
    ]
    return template_key, rooms


def add_rooms(db: Session, inspection_id: str, rooms: list[dict]) -> None:
    """rooms con la forma de `data.rooms` del evento INSPECCION_CREADA."""
    for room in rooms:
        db.add(
            Room(
                id=room["room_id"],
                inspection_id=inspection_id,
                template_key=room["template_key"],
                name=room["name"],
                position=room["position"],
            )
        )
        db.flush()
        db.add_all(
            Element(id=e["element_id"], room_id=room["room_id"], name=e["name"], position=e["position"], note="")
            for e in room["elements"]
        )
    db.flush()


def create_inspection(
    ctx: Ctx, property_id: str, user: User, body: schemas.InspectionIn, templates: dict
) -> tuple[Inspection, str]:
    db, user_id = ctx.db, user.id
    begin_write(db)
    role = membership(db, property_id, user_id).role
    db.get(Property, property_id, with_for_update=True)
    existing = {i.kind: i for i in db.scalars(select(Inspection).where(Inspection.property_id == property_id))}
    if body.kind in existing:
        raise invalid_state("Ya existe una inspección de ese tipo en esta vivienda.")
    entry = None
    if body.kind == "SALIDA":
        entry = existing.get("ENTRADA")
        if entry is None or entry.status != "CERRADA":
            raise invalid_state("La salida necesita una entrada cerrada.")
        template_key, rooms = _entry_structure(db, entry)
    else:
        if not body.template_key:
            raise validation("template_key", "Es obligatorio en la entrada.")
        template_key = body.template_key
        rooms = rooms_from_template(templates, template_key)

    inspection = Inspection(
        id=new_id(),
        property_id=property_id,
        kind=body.kind,
        based_on_id=entry.id if entry else None,
        created_by=user_id,
        created_at=now_ts(),
    )
    db.add(inspection)
    db.flush()
    for room in rooms:
        room["room_id"] = new_id()
        for element in room["elements"]:
            element["element_id"] = new_id()
    add_rooms(db, inspection.id, rooms)
    data = {
        "property_id": property_id,
        "kind": body.kind,
        "based_on": inspection.based_on_id,
        "template_key": template_key,
        "rooms": rooms,
    }
    append_event(db, inspection.id, EventType.INSPECCION_CREADA, user_id, data, at=inspection.created_at)
    db.commit()
    return inspection, role


def reset_signatures(ctx: Ctx, inspection: Inspection, actor_id: str) -> list[str]:
    """Si había firmas, registra FIRMAS_REINICIADAS y vuelve a BORRADOR.

    Devuelve las claves de firmas dibujadas que hay que borrar tras el commit.
    """
    signatures = ctx.db.scalars(select(Signature).where(Signature.inspection_id == inspection.id)).all()
    if not signatures:
        return []
    append_event(ctx.db, inspection.id, EventType.FIRMAS_REINICIADAS, actor_id, {"reason": "EDICION"})
    keys = [s.drawn_key for s in signatures if s.drawn_key]
    ids = [s.id for s in signatures]
    ctx.db.execute(delete(SignerPii).where(SignerPii.signature_id.in_(ids)))
    ctx.db.execute(delete(Signature).where(Signature.id.in_(ids)))
    inspection.status = "BORRADOR"
    return keys
