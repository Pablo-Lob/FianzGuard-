"""Verificación completa de una inspección sellada (docs/architecture/hashing.md, §6).

Sin E/S: quien llama aporta las filas de la BD y el SHA-256 de cada fichero en disco.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.domain.canonical import CanonicalError
from app.domain.chain import EventType, ProblemCode, VerifyProblem, verify_chain
from app.domain.seal import root_hash, state_digest, verify_root_mac


def live_photos(chain: Iterable[Mapping[str, Any]]) -> list[tuple[str, str]]:
    """Pares (photo_id, sha256_stored) de las fotos añadidas y no retiradas según la cadena."""
    added: dict[str, str] = {}
    for event in chain:
        if event["type"] == EventType.FOTO_ANADIDA:
            added[event["data"]["photo_id"]] = event["data"]["sha256_stored"]
        elif event["type"] == EventType.FOTO_RETIRADA:
            added.pop(event["data"]["photo_id"], None)
    return list(added.items())


def _check_closing(
    inspection_id: str, chain: Sequence[Mapping[str, Any]], rooms: Iterable[Mapping[str, Any]], photo_count: int
) -> list[VerifyProblem]:
    closing = chain[-1] if chain else None
    if closing is None or closing.get("type") != EventType.CERRADA or not isinstance(closing.get("data"), Mapping):
        return [VerifyProblem(ProblemCode.CHAIN_BROKEN, "la cadena no termina en un evento CERRADA")]
    problems: list[VerifyProblem] = []
    seq = len(chain)
    try:
        digest = state_digest(inspection_id, rooms)
    except CanonicalError as exc:
        problems.append(VerifyProblem(ProblemCode.STATE_DIGEST, f"estado no canónico: {exc}", seq))
    else:
        if digest != closing["data"].get("state_digest"):
            problems.append(VerifyProblem(ProblemCode.STATE_DIGEST, "el estado de las tablas no coincide", seq))
    if closing["data"].get("photo_count") != photo_count:
        problems.append(
            VerifyProblem(ProblemCode.PHOTO_COUNT, f"CERRADA indica {closing['data'].get('photo_count')!r} fotos", seq)
        )
    return problems


def _check_photos(photos: Sequence[tuple[str, str]], disk_sha: Mapping[str, str | None]) -> list[VerifyProblem]:
    problems: list[VerifyProblem] = []
    for photo_id, expected in photos:
        actual = disk_sha.get(photo_id)
        if actual is None:
            problems.append(VerifyProblem(ProblemCode.PHOTO_MISSING, "el fichero no está", photo_id=photo_id))
        elif actual != expected:
            problems.append(VerifyProblem(ProblemCode.PHOTO_HASH, "el SHA-256 en disco no coincide", photo_id=photo_id))
    return problems


def verify_inspection(
    inspection_id: str,
    chain: Sequence[Mapping[str, Any]],
    rooms: Iterable[Mapping[str, Any]],
    photos: Sequence[tuple[str, str]],
    disk_sha: Mapping[str, str | None],
    seal_root: str,
    seal_mac: str,
    seal_key: str,
    qr_root: str | None = None,
) -> list[VerifyProblem]:
    """Pasos 1-4 de la verificación. Lista vacía = íntegra.

    photos: (photo_id, sha256_stored) de las fotos no retiradas según la BD.
    disk_sha: photo_id -> SHA-256 del fichero en disco (None si falta).
    """
    problems = verify_chain(inspection_id, chain)
    problems += _check_closing(inspection_id, chain, rooms, len(photos))
    problems += _check_photos(photos, disk_sha)

    try:
        root = root_hash(inspection_id, len(chain), chain[-1].get("hash") if chain else "", photos)
    except CanonicalError as exc:
        root = None
        problems.append(VerifyProblem(ProblemCode.ROOT_MISMATCH, f"no se puede recalcular la raíz: {exc}"))
    else:
        if root != seal_root:
            problems.append(VerifyProblem(ProblemCode.ROOT_MISMATCH, "la raíz recalculada no coincide con el sello"))
    try:
        if not verify_root_mac(seal_key, seal_root, seal_mac):
            problems.append(VerifyProblem(ProblemCode.MAC_INVALID, "el HMAC del sello no es válido"))
    except CanonicalError as exc:
        problems.append(VerifyProblem(ProblemCode.MAC_INVALID, f"raíz del sello no válida: {exc}"))
    if qr_root is not None and qr_root != (root if root is not None else seal_root):
        problems.append(VerifyProblem(ProblemCode.QR_ROOT_MISMATCH, "la raíz del QR no coincide"))
    return problems
