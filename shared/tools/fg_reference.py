"""Implementación de referencia (solo stdlib) del formato canónico v1 de FianzaGuard.

Es la fuente de verdad de docs/architecture/hashing.md. backend/app/domain y
frontend/src/domain se implementan por separado y deben reproducir exactamente
los resultados de shared/hash-vectors.json, que se generan con este módulo.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import unicodedata
from typing import Any

FORMAT_VERSION = 1
MAX_SAFE_INT = 2**53 - 1
# Siempre con fullmatch: con match y "$" se colaba un salto de línea final. [0-9] y no \d, que admite otros dígitos.
KEY_RE = re.compile(r"[a-z][a-z0-9_]*")
HEX64_RE = re.compile(r"[0-9a-f]{64}")
NONCE_RE = re.compile(r"[0-9a-fA-F]{32}")
TIMESTAMP_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z")

GENESIS_PREFIX = "fianzaguard:genesis:v1:"
EVENT_PREFIX = b"fianzaguard:event:v1\n"
ROOT_PREFIX = b"fianzaguard:root:v1\n"
STATE_PREFIX = b"fianzaguard:state:v1\n"


class CanonicalError(ValueError):
    pass


def normalize_text(value: str) -> str:
    """Normalización de entrada: NFC y rechazo de controles (salvo \\n) y surrogates."""
    for ch in value:
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            raise CanonicalError("surrogate suelto")
        if (cp < 0x20 and ch != "\n") or cp == 0x7F:
            raise CanonicalError(f"carácter de control U+{cp:04X}")
    return unicodedata.normalize("NFC", value)


def _check(value: Any) -> None:
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INT:
            raise CanonicalError("entero fuera de rango seguro")
        return
    if isinstance(value, float):
        raise CanonicalError("floats no permitidos")
    if isinstance(value, str):
        if normalize_text(value) != value:
            raise CanonicalError("cadena no normalizada en NFC")
        return
    if isinstance(value, list):
        for item in value:
            _check(item)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or not KEY_RE.fullmatch(key):
                raise CanonicalError(f"clave no permitida: {key!r}")
            _check(item)
        return
    raise CanonicalError(f"tipo no permitido: {type(value).__name__}")


def canonical(value: Any) -> str:
    _check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_bytes(value: Any) -> bytes:
    return canonical(value).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def genesis_hash(inspection_id: str) -> str:
    return sha256_hex((GENESIS_PREFIX + inspection_id).encode("utf-8"))


def event_body(inspection_id: str, seq: int, type_: str, actor: str, at: str, data: dict) -> dict:
    if not TIMESTAMP_RE.fullmatch(at):
        raise CanonicalError("timestamp con formato incorrecto")
    return {
        "v": FORMAT_VERSION,
        "inspection_id": inspection_id,
        "seq": seq,
        "type": type_,
        "actor": actor,
        "at": at,
        "data": data,
    }


def event_hash(prev_hash: str, body: dict) -> str:
    if not HEX64_RE.fullmatch(prev_hash):
        raise CanonicalError("prev_hash inválido")
    return sha256_hex(EVENT_PREFIX + prev_hash.encode("ascii") + b"\n" + canonical_bytes(body))


def build_chain(inspection_id: str, events: list[dict]) -> list[dict]:
    """events: [{type, actor, at, data}] -> [{seq, ..., prev_hash, hash}]"""
    prev = genesis_hash(inspection_id)
    out = []
    for i, ev in enumerate(events, start=1):
        body = event_body(inspection_id, i, ev["type"], ev["actor"], ev["at"], ev["data"])
        h = event_hash(prev, body)
        out.append({**body, "canonical": canonical(body), "prev_hash": prev, "hash": h})
        prev = h
    return out


def verify_chain(inspection_id: str, chain: list[dict]) -> bool:
    prev = genesis_hash(inspection_id)
    last_at = ""
    for i, ev in enumerate(chain, start=1):
        if ev["seq"] != i or ev["prev_hash"] != prev or ev["at"] < last_at:
            return False
        body = event_body(inspection_id, ev["seq"], ev["type"], ev["actor"], ev["at"], ev["data"])
        if event_hash(prev, body) != ev["hash"]:
            return False
        prev, last_at = ev["hash"], ev["at"]
    return True


def state_digest(inspection_id: str, rooms: list[dict]) -> str:
    """rooms: [{room_id, name, position, elements: [{element_id, name, position, status, note, photo_ids}]}]"""
    snapshot = {
        "v": FORMAT_VERSION,
        "inspection_id": inspection_id,
        "rooms": [
            {
                "room_id": r["room_id"],
                "name": r["name"],
                "position": r["position"],
                "elements": [
                    {
                        "element_id": e["element_id"],
                        "name": e["name"],
                        "position": e["position"],
                        "status": e["status"],
                        "note": e["note"],
                        "photo_ids": sorted(e["photo_ids"]),
                    }
                    for e in sorted(r["elements"], key=lambda e: e["position"])
                ],
            }
            for r in sorted(rooms, key=lambda r: r["position"])
        ],
    }
    return sha256_hex(STATE_PREFIX + canonical_bytes(snapshot))


def root_hash(inspection_id: str, event_count: int, last_event_hash: str, photos: list[tuple[str, str]]) -> str:
    """photos: [(photo_id, sha256_stored)] de las fotos no retiradas, en cualquier orden."""
    payload = {
        "v": FORMAT_VERSION,
        "inspection_id": inspection_id,
        "event_count": event_count,
        "last_event_hash": last_event_hash,
        "photos": [[pid, sha] for pid, sha in sorted(photos)],
    }
    return sha256_hex(ROOT_PREFIX + canonical_bytes(payload))


def seal_mac(seal_key: str, root: str, sealed: dict) -> str:
    """sealed = {pdf_sha256, sealed_at, property: {address, reference, contract_start, deposit_cents}}."""
    prop = sealed["property"]
    payload = {
        "v": 1,
        "root": root,
        "pdf_sha256": sealed["pdf_sha256"],
        "sealed_at": sealed["sealed_at"],
        "property": {k: prop[k] for k in ("address", "reference", "contract_start", "deposit_cents")},
    }
    message = b"fianzaguard:seal:v1\n" + canonical_bytes(payload)
    return hmac.new(seal_key.encode("utf-8"), message, hashlib.sha256).hexdigest()


def name_commit(nonce_hex: str, full_name: str) -> str:
    if not NONCE_RE.fullmatch(nonce_hex):
        raise CanonicalError("nonce inválido")
    return sha256_hex(bytes.fromhex(nonce_hex) + normalize_text(full_name).encode("utf-8"))
