"""Alta de eventos en la cadena y reconstrucción para verificarla."""

from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import now_ts
from app.domain.canonical import canonical
from app.domain.chain import EventType, event_body, event_hash, genesis_hash
from app.models import AuditEvent

logger = logging.getLogger(__name__)


def load_events(db: Session, inspection_id: str) -> list[AuditEvent]:
    query = select(AuditEvent).where(AuditEvent.inspection_id == inspection_id).order_by(AuditEvent.seq)
    return list(db.scalars(query))


def append_event(
    db: Session, inspection_id: str, type_: EventType, actor: str, data: dict, at: str | None = None
) -> AuditEvent:
    """El llamante debe tener bloqueada la inspección (begin_write + UPDATE de su fila)."""
    query = select(AuditEvent).where(AuditEvent.inspection_id == inspection_id).order_by(AuditEvent.seq.desc())
    last = db.scalars(query.limit(1)).first()
    seq = last.seq + 1 if last else 1
    prev = last.hash if last else genesis_hash(inspection_id)
    moment = at or now_ts()
    if last and moment < last.occurred_at:
        moment = last.occurred_at  # un ajuste del reloj no puede romper el orden de la cadena
    body = event_body(inspection_id, seq, type_.value, actor, moment, data)
    record = AuditEvent(
        inspection_id=inspection_id,
        seq=seq,
        type=type_.value,
        actor_id=actor,
        occurred_at=moment,
        payload=canonical(body),
        prev_hash=prev,
        hash=event_hash(prev, body),
    )
    db.add(record)
    db.flush()
    return record


def event_data(record: AuditEvent) -> dict:
    return json.loads(record.payload)["data"]


def _stored_data(record: AuditEvent):
    try:
        return json.loads(record.payload)["data"]
    except (json.JSONDecodeError, KeyError, TypeError):
        logger.warning("Evento %s con payload ilegible", record.id, exc_info=True)
        return None  # verify_chain informa de EVENT_HASH


def to_chain(records: list[AuditEvent]) -> list[dict]:
    """Cuerpo reconstruido desde las columnas: cualquier columna alterada deja de cuadrar con `payload`."""
    return [
        {
            "seq": record.seq,
            "type": record.type,
            "actor": record.actor_id,
            "at": record.occurred_at,
            "data": _stored_data(record),
            "canonical": record.payload,
            "prev_hash": record.prev_hash,
            "hash": record.hash,
        }
        for record in records
    ]
