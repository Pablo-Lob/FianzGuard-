"""Resumen de estado, hash raíz, sello HMAC y compromiso del nombre (hashing.md, §3-§5)."""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.domain.canonical import FORMAT_VERSION, CanonicalError, canonical_bytes, is_hex64, normalize_text, sha256_hex

STATE_PREFIX = b"fianzaguard:state:v1\n"
ROOT_PREFIX = b"fianzaguard:root:v1\n"
SEAL_PREFIX = b"fianzaguard:seal:v1\n"
SIGNED_PREFIX = b"fianzaguard:signed:v1\n"
PROPERTY_FIELDS = ("address", "reference", "contract_start", "deposit_cents")
NAME_NONCE_BYTES = 16
NONCE_RE = re.compile(rf"[0-9a-fA-F]{{{NAME_NONCE_BYTES * 2}}}")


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


def seal_mac(seal_key: str, root: str, sealed: Mapping[str, Any]) -> str:
    """HMAC del sello: la raíz y lo que se muestra o se comprueba fuera de la cadena.

    sealed: {pdf_sha256, sealed_at, property: {address, reference, contract_start, deposit_cents}}.
    """
    if not seal_key:
        raise ValueError("la clave del sello no puede estar vacía")
    if not is_hex64(root):
        raise CanonicalError("root debe ser hexadecimal en minúsculas de 64 caracteres")
    prop = sealed["property"]
    payload = {
        "v": FORMAT_VERSION,
        "root": root,
        "pdf_sha256": sealed["pdf_sha256"],
        "sealed_at": sealed["sealed_at"],
        "property": {key: prop[key] for key in PROPERTY_FIELDS},
    }
    return hmac.new(seal_key.encode("utf-8"), SEAL_PREFIX + canonical_bytes(payload), hashlib.sha256).hexdigest()


def verify_seal_mac(seal_key: str, root: str, sealed: Mapping[str, Any], mac: str) -> bool:
    """Comparación en tiempo constante del HMAC del sello."""
    if not isinstance(mac, str) or not mac.isascii():
        return False
    return hmac.compare_digest(seal_mac(seal_key, root, sealed), mac)


def name_commit(nonce_hex: str, full_name: str) -> str:
    """SHA256(nonce de 16 bytes || utf8(NFC(nombre)))."""
    if NONCE_RE.fullmatch(nonce_hex) is None:
        raise CanonicalError(f"el nonce debe ser hexadecimal de {NAME_NONCE_BYTES} bytes")
    nonce = bytes.fromhex(nonce_hex)
    return sha256_hex(nonce + normalize_text(full_name).encode("utf-8"))


def signed_mac(seal_key: str, root: str, pdf_sha256: str, signed_pdf_sha256: str, external_token: str) -> str:
    """HMAC que liga el PDF firmado por el motor externo con el sello. No sustituye a `seal_mac` (inmutable)."""
    if not seal_key:
        raise ValueError("la clave del sello no puede estar vacía")
    if not (is_hex64(root) and is_hex64(pdf_sha256) and is_hex64(signed_pdf_sha256)):
        raise CanonicalError("root y los hashes del PDF deben ser hexadecimales en minúsculas de 64 caracteres")
    payload = {
        "v": FORMAT_VERSION,
        "root": root,
        "pdf_sha256": pdf_sha256,
        "signed_pdf_sha256": signed_pdf_sha256,
        "external_token": external_token,
    }
    return hmac.new(seal_key.encode("utf-8"), SIGNED_PREFIX + canonical_bytes(payload), hashlib.sha256).hexdigest()
