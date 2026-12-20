"""Carga shared/demo-data.json (datos ficticios, con sus fechas de demostración).

Uso:  python -m app.seed [--export-pdf demo/entrada.pdf]
"""

from __future__ import annotations

import argparse
import io
import json
import logging
from pathlib import Path

from PIL import Image

from app.config import Settings
from app.db import begin_write, init_db, make_engine, make_session_factory
from app.deps import Ctx
from app.domain.canonical import sha256_hex
from app.domain.chain import EventType
from app.models import (
    Comment,
    Inspection,
    Photo,
    Property,
    PropertyMember,
    Seal,
    Signature,
    SignerPii,
    User,
    new_id,
)
from app.security import hash_password
from app.services.events import append_event
from app.services.images import make_thumbnail
from app.services.inspections import add_rooms, element_of
from app.services.sealing import seal_inspection
from app.storage import LocalStorage, Storage, new_key

logger = logging.getLogger("app.seed")


def _load_people(ctx: Ctx, demo: dict, at: str) -> None:
    for user in demo["users"]:
        ctx.db.add(
            User(
                id=user["id"],
                email=user["email"],
                password_hash=hash_password(user["password"]),
                display_name=user["display_name"],
                created_at=at,
            )
        )
    ctx.db.flush()
    data = dict(demo["property"])
    members = data.pop("members")
    ctx.db.add(Property(created_at=at, **data))
    ctx.db.flush()
    ctx.db.add_all(PropertyMember(property_id=data["id"], **member) for member in members)
    ctx.db.flush()


def _load_photo(ctx: Ctx, shared: Path, files: dict, inspection_id: str, event: dict) -> None:
    data = event["data"]
    content = (shared / files[data["photo_id"]]).read_bytes()
    if sha256_hex(content) != data["sha256_stored"]:
        raise RuntimeError(f"la foto demo {data['photo_id']} no coincide con su hash")
    with Image.open(io.BytesIO(content)) as image:
        thumb = make_thumbnail(image.convert("RGB"))
    photo = Photo(
        id=data["photo_id"],
        inspection_id=inspection_id,
        element_id=data["element_id"],
        storage_key=new_key("photos", "png"),
        thumb_key=new_key("thumbs", "jpg"),
        mime=data["mime"],
        size_bytes=data["size_bytes"],
        width=data["width"],
        height=data["height"],
        sha256_original=data["sha256_original"],
        sha256_stored=data["sha256_stored"],
        created_at=event["at"],
        uploaded_by=event["actor"],
    )
    ctx.storage.put(photo.storage_key, content)
    ctx.storage.put(photo.thumb_key, thumb)
    ctx.db.add(photo)


def _apply(ctx: Ctx, shared: Path, files: dict, inspection_id: str, event: dict) -> None:
    """Reproduce en las tablas el efecto de un evento."""
    data = event["data"]
    match event["type"]:
        case EventType.INSPECCION_CREADA:
            add_rooms(ctx.db, inspection_id, data["rooms"])
        case EventType.ELEMENTO_ACTUALIZADO:
            element = element_of(ctx.db, inspection_id, data["element_id"])
            element.status, element.note, element.updated_at = data["status"], data["note"], event["at"]
        case EventType.FOTO_ANADIDA:
            _load_photo(ctx, shared, files, inspection_id, event)
        case EventType.COMENTARIO_ANADIDO:
            ctx.db.add(
                Comment(
                    id=data["comment_id"],
                    inspection_id=inspection_id,
                    element_id=data["element_id"],
                    user_id=event["actor"],
                    text=data["text"],
                    created_at=event["at"],
                )
            )
        case EventType.FIRMADA:
            pass  # las firmas se cargan aparte
        case _:
            raise RuntimeError(f"tipo de evento no contemplado en el seed: {event['type']}")


def _load_inspection(ctx: Ctx, shared: Path, files: dict, property_id: str, source: dict) -> None:
    events = source["events"]
    inspection = Inspection(
        id=source["id"],
        property_id=property_id,
        kind=source["kind"],
        based_on_id=source["based_on"],
        created_by=source["created_by"],
        created_at=events[0]["at"],
        status="BORRADOR",
    )
    ctx.db.add(inspection)
    ctx.db.flush()
    closing = None
    for event in events:
        if event["type"] == EventType.CERRADA:
            closing = event
            continue
        _apply(ctx, shared, files, inspection.id, event)
        record = append_event(
            ctx.db, inspection.id, EventType(event["type"]), event["actor"], event["data"], at=event["at"]
        )
        if record.hash != event["hash"]:
            raise RuntimeError(f"el evento {event['seq']} no reproduce el hash demo")
    for signature in source["signatures"]:
        seq, commit = next(
            (e["seq"], e["data"]["name_commit"])
            for e in events
            if e["type"] == EventType.FIRMADA and e["data"]["role"] == signature["role"]
        )
        row = Signature(
            id=new_id(),
            inspection_id=inspection.id,
            user_id=signature["user_id"],
            role=signature["role"],
            signed_at=signature["signed_at"],
            event_seq=seq,
            name_commit=commit,
        )
        ctx.db.add(row)
        ctx.db.flush()
        ctx.db.add(SignerPii(signature_id=row.id, full_name=signature["full_name"], nonce=signature["nonce"]))
    inspection.version = len(events)
    inspection.status = source["status"] if closing is None else "FIRMADA_AMBOS"
    if closing is not None:
        seal, _ = seal_inspection(ctx, inspection, closing["actor"], at=closing["at"])
        if seal.root_hash != source["seal"]["root_hash"]:
            raise RuntimeError("la raíz calculada no coincide con la del sello demo")
    ctx.db.flush()


def load_demo(ctx: Ctx) -> bool:
    """Devuelve False si la demo ya estaba cargada."""
    shared = ctx.settings.shared_dir
    demo = json.loads((shared / "demo-data.json").read_text(encoding="utf-8"))
    begin_write(ctx.db)
    if ctx.db.get(Property, demo["property"]["id"]):
        ctx.db.rollback()
        return False
    files = {photo["photo_id"]: photo["file"] for photo in demo["photos"]}
    _load_people(ctx, demo, demo["inspections"][0]["events"][0]["at"])
    for source in sorted(demo["inspections"], key=lambda i: i["kind"]):  # ENTRADA antes que SALIDA
        _load_inspection(ctx, shared, files, demo["property"]["id"], source)
    ctx.db.commit()
    return True


def export_entry_pdf(ctx: Ctx, target: Path) -> None:
    demo = json.loads((ctx.settings.shared_dir / "demo-data.json").read_text(encoding="utf-8"))
    entry = next(i for i in demo["inspections"] if i["kind"] == "ENTRADA")
    seal = ctx.db.get(Seal, entry["id"])
    data = ctx.storage.get(seal.pdf_key) if seal and seal.pdf_key else None
    if data is None:
        raise RuntimeError("no hay PDF sellado de la entrada demo")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    logger.info("PDF de la entrada demo en %s", target)


def main(argv: list[str] | None = None, settings: Settings | None = None, storage: Storage | None = None) -> None:
    parser = argparse.ArgumentParser(description="Carga los datos demo.")
    parser.add_argument("--export-pdf", type=Path, help="copia el PDF sellado de la entrada")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = settings or Settings()
    if settings.env == "prod":
        raise SystemExit("El seed demo tiene contraseñas públicas: no se carga en producción.")
    engine = make_engine(settings.database_url)
    init_db(engine)
    with make_session_factory(engine)() as session:
        ctx = Ctx(session, settings, storage or LocalStorage(settings.storage_dir))
        logger.info("Datos demo cargados." if load_demo(ctx) else "Los datos demo ya estaban cargados.")
        if args.export_pdf:
            export_entry_pdf(ctx, args.export_pdf)
    engine.dispose()


if __name__ == "__main__":
    main()
