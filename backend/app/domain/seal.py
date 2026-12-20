"""Resumen de estado, hash raíz, sello HMAC y compromiso del nombre (hashing.md, §3-§5)."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.domain.canonical import FORMAT_VERSION, CanonicalError, canonical_bytes, is_hex64, normalize_text, sha256_hex

STATE_PREFIX = b"fianzaguard:state:v1\n"
ROOT_PREFIX = b"fianzaguard:root:v1\n"
NAME_NONCE_BYTES = 16


def state_digest(inspection_id: str, rooms: Iterable[Mapping[str, Any]]) -> str:
    """rooms: [{room_id, name, position, elements: [{element_id, name, position, status, note, photo_ids}]}].

    photo_ids debe contener solo las fotos no retiradas; aquí se ordenan, igual que estancias y
    elementos (por position).
    """
    snapshot = {
        "v": FORMAT_VERSION,
        "inspection_id": inspection_id,
        "rooms": [
            {
                "room_id": room["room_id"],
                "name": room["name"],
                "position": room["position"],
                "elements": [
                    {
                        "element_id": element["element_id"],
                        "name": element["name"],
                        "position": element["position"],
                        "status": element["status"],
                        "note": element["note"],
                        "photo_ids": sorted(element["photo_ids"]),
                    }
                    for element in sorted(room["elements"], key=lambda e: e["position"])
                ],
            }
            for room in sorted(rooms, key=lambda r: r["position"])
        ],
    }
    return sha256_hex(STATE_PREFIX + canonical_bytes(snapshot))


def root_hash(inspection_id: str, event_count: int, last_event_hash: str, photos: Iterable[Sequence[str]]) -> str:
    """photos: pares (photo_id, sha256_stored) de las fotos no retiradas, en cualquier orden."""
    if not is_hex64(last_event_hash):
        raise CanonicalError("last_event_hash debe ser hexadecimal en minúsculas de 64 caracteres")
    pairs = []
    for pair in photos:
        photo_id, sha = pair
        if not is_hex64(sha):
            raise CanonicalError(f"sha256_stored inválido para la foto {photo_id!r}")
        pairs.append([photo_id, sha])
    payload = {
        "v": FORMAT_VERSION,
        "inspection_id": inspection_id,
        "event_count": event_count,
        "last_event_hash": last_event_hash,
        "photos": sorted(pairs),
    }
    return sha256_hex(ROOT_PREFIX + canonical_bytes(payload))


def root_mac(seal_key: str, root: str) -> str:
    if not seal_key:
        raise ValueError("la clave del sello no puede estar vacía")
    if not is_hex64(root):
        raise CanonicalError("root debe ser hexadecimal en minúsculas de 64 caracteres")
    return hmac.new(seal_key.encode("utf-8"), root.encode("ascii"), hashlib.sha256).hexdigest()


def verify_root_mac(seal_key: str, root: str, mac: str) -> bool:
    """Comparación en tiempo constante del HMAC del sello."""
    if not isinstance(mac, str) or not mac.isascii():
        return False
    return hmac.compare_digest(root_mac(seal_key, root), mac)


def name_commit(nonce_hex: str, full_name: str) -> str:
    """SHA256(nonce de 16 bytes || utf8(NFC(nombre)))."""
    try:
        nonce = bytes.fromhex(nonce_hex)
    except ValueError as exc:
        raise CanonicalError("el nonce debe ser hexadecimal") from exc
    if len(nonce) != NAME_NONCE_BYTES:
        raise CanonicalError(f"el nonce debe tener {NAME_NONCE_BYTES} bytes")
    return sha256_hex(nonce + normalize_text(full_name).encode("utf-8"))
