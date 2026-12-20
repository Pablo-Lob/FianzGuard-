"""Comparativa entrada/salida."""

from __future__ import annotations

from app import schemas
from app.deps import Ctx
from app.errors import invalid_state
from app.models import Inspection, Property
from app.services.inspections import photo_out, room_tree

SEVERITY = {"BUENO": 0, "DESGASTE_NORMAL": 1, "DANADO": 2, "FALTA": 3}


def classify(entry: str | None, exit_: str | None) -> tuple[str, bool]:
    """(cambio, imputable). Imputable: empeora hasta DANADO o FALTA."""
    if entry is None or exit_ is None:
        return "SIN_DATOS", False
    difference = SEVERITY[exit_] - SEVERITY[entry]
    if difference > 0:
        return "EMPEORA", exit_ in ("DANADO", "FALTA")
    return ("IGUAL" if difference == 0 else "MEJORA"), False


def compare(ctx: Ctx, exit_inspection: Inspection) -> schemas.ComparisonOut:
    if exit_inspection.kind != "SALIDA" or exit_inspection.based_on_id is None:
        raise invalid_state("La comparativa se pide sobre una inspección de salida.")
    # la salida copia las posiciones de la entrada
    entry_nodes = {node.room.position: node for node in room_tree(ctx.db, exit_inspection.based_on_id)}
    items = []
    for node in room_tree(ctx.db, exit_inspection.id):
        entry_node = entry_nodes[node.room.position]
        entry_elements = {e.position: e for e in entry_node.elements}
        for element in node.elements:
            before = entry_elements[element.position]
            change, imputable = classify(before.status, element.status)
            items.append(
                schemas.ComparisonItem(
                    room=node.room.name,
                    element=element.name,
                    entry_status=before.status,
                    exit_status=element.status,
                    change=change,
                    imputable=imputable,
                    entry_photos=[photo_out(ctx, p) for p in entry_node.photos.get(before.id, [])],
                    exit_photos=[photo_out(ctx, p) for p in node.photos.get(element.id, [])],
                    entry_note=before.note,
                    exit_note=element.note,
                )
            )
    worsened = [item for item in items if item.change == "EMPEORA"]
    imputable_count = sum(item.imputable for item in worsened)
    return schemas.ComparisonOut(
        entry_id=exit_inspection.based_on_id,
        exit_id=exit_inspection.id,
        deposit_cents=ctx.db.get(Property, exit_inspection.property_id).deposit_cents,
        items=items,
        summary=schemas.ComparisonSummary(
            worsened=len(worsened), imputable=imputable_count, wear=len(worsened) - imputable_count
        ),
    )
