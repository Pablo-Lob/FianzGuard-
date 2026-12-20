"""Cierre, sello (hashing.md §4-§5) y generación del informe."""

from __future__ import annotations

import logging

from app.deps import Ctx
from app.domain.canonical import sha256_hex
from app.domain.chain import EventType, verify_chain
from app.domain.seal import root_hash, seal_mac, state_digest
from app.errors import invalid_state
from app.models import Inspection, Property, Seal
from app.services.events import append_event, load_events, to_chain
from app.services.inspections import RoomTree, comments_of, room_tree, signatures_of, verify_url
from app.services.pdf import Report, ReportElement, ReportPhoto, render_report
from app.storage import new_key

logger = logging.getLogger(__name__)


def state_snapshot(tree: list[RoomTree]) -> list[dict]:
    return [
        {
            "room_id": node.room.id,
            "name": node.room.name,
            "position": node.room.position,
            "elements": [
                {
                    "element_id": e.id,
                    "name": e.name,
                    "position": e.position,
                    "status": e.status,
                    "note": e.note,
                    "photo_ids": [p.id for p in node.photos.get(e.id, [])],
                }
                for e in node.elements
            ],
        }
        for node in tree
    ]


def photo_pairs(tree: list[RoomTree]) -> list[tuple[str, str]]:
    return [(p.id, p.sha256_stored) for node in tree for e in node.elements for p in node.photos.get(e.id, [])]


def sealed_data(prop: Property, pdf_sha256: str, sealed_at: str) -> dict:
    """Lo que el HMAC del sello cubre además de la raíz."""
    return {
        "pdf_sha256": pdf_sha256,
        "sealed_at": sealed_at,
        "property": {
            "address": prop.address,
            "reference": prop.reference,
            "contract_start": prop.contract_start,
            "deposit_cents": prop.deposit_cents,
        },
    }


def build_report(ctx: Ctx, inspection: Inspection, seal: tuple[str, str] | None = None) -> bytes:
    """seal = (root_hash, sealed_at); sin él se marca como BORRADOR."""
    prop = ctx.db.get(Property, inspection.property_id)
    rooms = []
    targets: dict[str | None, str] = {}
    for node in room_tree(ctx.db, inspection.id):
        elements = [
            ReportElement(
                e.name,
                e.status,
                e.note,
                [
                    ReportPhoto(p.sha256_original, p.sha256_stored, ctx.storage.get(p.thumb_key))
                    for p in node.photos.get(e.id, [])
                ],
            )
            for e in node.elements
        ]
        rooms.append((node.room.name, elements))
        targets.update({e.id: f"{e.name} · {node.room.name}" for e in node.elements})
    report = Report(
        inspection_id=inspection.id,
        kind=inspection.kind,
        reference=prop.reference,
        address=prop.address,
        contract_start=prop.contract_start,
        deposit_cents=prop.deposit_cents,
        rooms=rooms,
        signatures=[(s.role, name, s.signed_at) for s, name in signatures_of(ctx.db, inspection.id)],
        comments=[
            (c.author_role, c.text, c.created_at, targets.get(c.element_id, ""))
            for c in comments_of(ctx.db, inspection)
        ],
    )
    if seal:
        report.root_hash, report.sealed_at = seal
        report.verify_url = verify_url(ctx.settings.public_base_url, inspection.id, report.root_hash)
    return render_report(report)


def _check_can_seal(ctx: Ctx, inspection: Inspection, tree: list[RoomTree]) -> None:
    """409 si la cadena existente no es íntegra, ya tiene un CERRADA o alguna foto vigente no cuadra en disco."""
    chain = to_chain(load_events(ctx.db, inspection.id))
    if verify_chain(inspection.id, chain):
        raise invalid_state("No se puede cerrar: la cadena de auditoría de la inspección no es íntegra.")
    if any(event["type"] == EventType.CERRADA for event in chain):
        raise invalid_state("No se puede cerrar: la inspección ya tiene un evento de cierre.")
    for node in tree:
        for photos in node.photos.values():
            for photo in photos:
                try:
                    data = ctx.storage.get(photo.storage_key)
                except (ValueError, OSError):
                    logger.warning("No se puede leer la foto %s al cerrar", photo.id, exc_info=True)
                    data = None
                if data is None or sha256_hex(data) != photo.sha256_stored:
                    raise invalid_state(
                        "No se puede cerrar: alguna foto falta o ha cambiado desde que se subió. Vuelve a subirla."
                    )


def seal_inspection(ctx: Ctx, inspection: Inspection, actor_id: str, at: str | None = None) -> tuple[Seal, str]:
    """Añade CERRADA, calcula la raíz y guarda el PDF. Devuelve el sello y la clave del PDF; no hace commit.

    Si algo falla después de escribir el PDF, el fichero se borra antes de propagar el error.
    """
    db = ctx.db
    db.flush()
    tree = room_tree(db, inspection.id)
    _check_can_seal(ctx, inspection, tree)
    pairs = photo_pairs(tree)
    digest = state_digest(inspection.id, state_snapshot(tree))
    closing = append_event(
        db, inspection.id, EventType.CERRADA, actor_id, {"state_digest": digest, "photo_count": len(pairs)}, at=at
    )
    count = len(load_events(db, inspection.id))
    root = root_hash(inspection.id, count, closing.hash, pairs)
    pdf = build_report(ctx, inspection, (root, closing.occurred_at))
    key = new_key("reports", "pdf")
    try:
        ctx.storage.put(key, pdf)
        pdf_digest = sha256_hex(pdf)
        sealed = sealed_data(db.get(Property, inspection.property_id), pdf_digest, closing.occurred_at)
        seal = Seal(
            inspection_id=inspection.id,
            root_hash=root,
            root_mac=seal_mac(ctx.settings.seal_key, root, sealed),
            event_count=count,
            photo_count=len(pairs),
            state_digest=digest,
            sealed_at=closing.occurred_at,
            pdf_key=key,
            pdf_sha256=pdf_digest,
        )
        db.add(seal)
        inspection.status = "CERRADA"
        inspection.closed_at = closing.occurred_at
        db.flush()
    except BaseException:
        ctx.storage.delete(key)
        raise
    return seal, key
