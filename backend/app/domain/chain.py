"""Cadena de eventos encadenada por hash (docs/architecture/hashing.md, §2 y §6.1)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.domain.canonical import (
    FORMAT_VERSION,
    CanonicalError,
    canonical,
    canonical_bytes,
    is_hex64,
    is_timestamp,
    sha256_hex,
)

GENESIS_PREFIX = "fianzaguard:genesis:v1:"
EVENT_PREFIX = b"fianzaguard:event:v1\n"


class EventType(StrEnum):
    INSPECCION_CREADA = "INSPECCION_CREADA"
    ELEMENTO_ACTUALIZADO = "ELEMENTO_ACTUALIZADO"
    FOTO_ANADIDA = "FOTO_ANADIDA"
    FOTO_RETIRADA = "FOTO_RETIRADA"
    COMENTARIO_ANADIDO = "COMENTARIO_ANADIDO"
    FIRMADA = "FIRMADA"
    FIRMAS_REINICIADAS = "FIRMAS_REINICIADAS"
    CERRADA = "CERRADA"


class ProblemCode(StrEnum):
    """Códigos de VerifyProblem (docs/architecture/api.md)."""

    CHAIN_BROKEN = "CHAIN_BROKEN"
    EVENT_HASH = "EVENT_HASH"
    SEQ_GAP = "SEQ_GAP"
    TIME_ORDER = "TIME_ORDER"
    STATE_DIGEST = "STATE_DIGEST"
    PHOTO_HASH = "PHOTO_HASH"
    PHOTO_MISSING = "PHOTO_MISSING"
    PHOTO_COUNT = "PHOTO_COUNT"
    ROOT_MISMATCH = "ROOT_MISMATCH"
    MAC_INVALID = "MAC_INVALID"
    QR_ROOT_MISMATCH = "QR_ROOT_MISMATCH"


@dataclass(frozen=True, slots=True)
class VerifyProblem:
    code: ProblemCode
    detail: str
    seq: int | None = None
    photo_id: str | None = None


def genesis_hash(inspection_id: str) -> str:
    return sha256_hex((GENESIS_PREFIX + inspection_id).encode("utf-8"))


def event_body(inspection_id: str, seq: int, type_: str, actor: str, at: str, data: Mapping[str, Any]) -> dict:
    """Cuerpo canónico de un evento; todas las claves siempre presentes."""
    if not is_timestamp(at):
        raise CanonicalError(f"marca de tiempo con formato incorrecto: {at!r}")
    return {
        "v": FORMAT_VERSION,
        "inspection_id": inspection_id,
        "seq": seq,
        "type": type_,
        "actor": actor,
        "at": at,
        "data": dict(data),
    }


def event_hash(prev_hash: str, body: Mapping[str, Any]) -> str:
    if not is_hex64(prev_hash):
        raise CanonicalError("prev_hash debe ser hexadecimal en minúsculas de 64 caracteres")
    return sha256_hex(EVENT_PREFIX + prev_hash.encode("ascii") + b"\n" + canonical_bytes(body))


def build_chain(inspection_id: str, events: Iterable[Mapping[str, Any]]) -> list[dict]:
    """[{type, actor, at, data}] -> [{v, inspection_id, seq, type, actor, at, data, canonical, prev_hash, hash}]."""
    prev = genesis_hash(inspection_id)
    chain: list[dict] = []
    for seq, event in enumerate(events, start=1):
        body = event_body(inspection_id, seq, event["type"], event["actor"], event["at"], event["data"])
        current = event_hash(prev, body)
        chain.append({**body, "canonical": canonical(body), "prev_hash": prev, "hash": current})
        prev = current
    return chain


def _recompute_hash(inspection_id: str, prev: str, event: Mapping[str, Any]) -> str:
    data = event.get("data")
    if not isinstance(data, Mapping):
        raise CanonicalError("data debe ser un objeto")
    version = event.get("v", FORMAT_VERSION)
    if type(version) is not int or version != FORMAT_VERSION:
        raise CanonicalError("versión de formato distinta de 1")
    if event.get("inspection_id", inspection_id) != inspection_id:
        raise CanonicalError("el evento pertenece a otra inspección")
    body = event_body(inspection_id, event.get("seq"), event.get("type"), event.get("actor"), event.get("at"), data)
    if "canonical" in event and event["canonical"] != canonical(body):
        raise CanonicalError("la forma canónica guardada no coincide con el cuerpo")
    return event_hash(prev, body)


def verify_chain(inspection_id: str, chain: Sequence[Mapping[str, Any]]) -> list[VerifyProblem]:
    """Comprueba seq contiguos, encadenado desde genesis, orden temporal y cada hash.

    Devuelve la lista de problemas (vacía si la cadena es íntegra). Tras un fallo sigue con el
    hash guardado del evento para que un único evento alterado no arrastre falsos positivos.
    """
    problems: list[VerifyProblem] = []
    prev = genesis_hash(inspection_id)
    last_at: str | None = None
    for expected_seq, event in enumerate(chain, start=1):
        seq = event.get("seq")
        if type(seq) is not int or seq != expected_seq:
            problems.append(
                VerifyProblem(ProblemCode.SEQ_GAP, f"se esperaba seq {expected_seq} y hay {seq!r}", expected_seq)
            )
        if event.get("prev_hash") != prev:
            problems.append(
                VerifyProblem(ProblemCode.CHAIN_BROKEN, "prev_hash no enlaza con el evento anterior", expected_seq)
            )
        at = event.get("at")
        if is_timestamp(at):
            if last_at is not None and at < last_at:
                problems.append(VerifyProblem(ProblemCode.TIME_ORDER, f"{at} es anterior a {last_at}", expected_seq))
            last_at = at
        stored = event.get("hash")
        try:
            recomputed = _recompute_hash(inspection_id, prev, event)
        except CanonicalError as exc:
            problems.append(VerifyProblem(ProblemCode.EVENT_HASH, f"evento no canónico: {exc}", expected_seq))
            recomputed = None
        else:
            if recomputed != stored:
                problems.append(VerifyProblem(ProblemCode.EVENT_HASH, "el hash recalculado no coincide", expected_seq))
        if is_hex64(stored):
            prev = stored
        elif recomputed is not None:
            prev = recomputed
    return problems
