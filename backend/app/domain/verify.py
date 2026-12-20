"""Verificación completa de una inspección sellada (docs/architecture/hashing.md, §6).

Sin E/S: quien llama aporta las filas de la BD, los datos del sello y el SHA-256 de cada foto en disco.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.domain.canonical import CanonicalError, canonical
from app.domain.chain import EventType, ProblemCode, VerifyProblem, verify_chain
from app.domain.seal import name_commit, root_hash, state_digest, verify_seal_mac

PHOTO_FIELDS = ("sha256_original", "width", "height", "size_bytes", "mime")


def is_photo_added(event: Mapping[str, Any]) -> bool:
    """FOTO_ANADIDA bien formado: data es un objeto y photo_id y sha256_stored son cadenas."""
    data = event.get("data")
    return (
        event.get("type") == EventType.FOTO_ANADIDA
        and isinstance(data, Mapping)
        and isinstance(data.get("photo_id"), str)
        and isinstance(data.get("sha256_stored"), str)
    )


def live_photos(chain: Iterable[Mapping[str, Any]]) -> list[tuple[str, str]]:
    """Pares (photo_id, sha256_stored) de las fotos añadidas y no retiradas según la cadena.

    Los eventos mal formados (data que no es un objeto, ids o hashes que no son cadenas) se ignoran:
    quien verifica los señala aparte y la raíz recalculada ya no cuadra con el sello.
    """
    added: dict[str, str] = {}
    for event in chain:
        data = event.get("data")
        if is_photo_added(event):
            added[data["photo_id"]] = data["sha256_stored"]
        elif event.get("type") == EventType.FOTO_RETIRADA and isinstance(data, Mapping):
            photo_id = data.get("photo_id")
            if isinstance(photo_id, str):
                added.pop(photo_id, None)
    return list(added.items())


def _check_closing(
    inspection_id: str, chain: Sequence[Mapping[str, Any]], rooms: Iterable[Mapping[str, Any]], photo_count: int
) -> list[VerifyProblem]:
    closing = chain[-1] if chain else None
    problems: list[VerifyProblem] = []
    if sum(1 for event in chain if event.get("type") == EventType.CERRADA) > 1:
        problems.append(VerifyProblem(ProblemCode.CHAIN_BROKEN, "hay más de un evento CERRADA"))
    if closing is None or closing.get("type") != EventType.CERRADA or not isinstance(closing.get("data"), Mapping):
        return [*problems, VerifyProblem(ProblemCode.CHAIN_BROKEN, "la cadena no termina en un evento CERRADA")]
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


def _by_type(chain: Iterable[Mapping[str, Any]], type_: EventType) -> list[Mapping[str, Any]]:
    return [e for e in chain if e.get("type") == type_ and isinstance(e.get("data"), Mapping)]


def _same(expected: Any, actual: Any) -> bool:
    """Igualdad estricta de valores; lo que no es canónico nunca coincide."""
    try:
        return canonical(expected) == canonical(actual)
    except CanonicalError:
        return False


def _signature_matches(row: Mapping[str, Any], event: Mapping[str, Any]) -> bool:
    commit = event["data"].get("name_commit")
    if row["user_id"] != event["actor"] or row["signed_at"] != event["at"]:
        return False
    if row.get("name_commit") not in (None, commit):
        return False
    if row["full_name"] is None or row["nonce"] is None:
        return bool(row["anonymized"])  # solo la baja de cuenta borra el nombre
    try:
        return name_commit(row["nonce"], row["full_name"]) == commit
    except CanonicalError:
        return False


def _check_records(chain: Sequence[Mapping[str, Any]], records: Mapping[str, Any]) -> list[VerifyProblem]:
    """Contrasta con la cadena lo que se muestra desde tablas que no entran en el state_digest."""
    problems: list[VerifyProblem] = []

    def mismatch(detail: str, photo_id: str | None = None, seq: int | None = None) -> None:
        seq = seq if type(seq) is int else None
        problems.append(VerifyProblem(ProblemCode.STATE_DIGEST, detail, seq=seq, photo_id=photo_id))

    for created in _by_type(chain, EventType.INSPECCION_CREADA)[:1]:
        for field in ("property_id", "kind"):
            if field in created["data"] and created["data"][field] != records[field]:
                mismatch(f"la inspección no coincide con la cadena: {field}")

    for event in _by_type(chain, EventType.FOTO_ANADIDA):
        if not is_photo_added(event):
            mismatch("evento FOTO_ANADIDA mal formado", seq=event.get("seq"))
    added = {e["data"]["photo_id"]: e for e in _by_type(chain, EventType.FOTO_ANADIDA) if is_photo_added(e)}
    in_chain = {photo_id for photo_id, _ in live_photos(chain)}
    for row in records["photos"]:
        if row["photo_id"] not in in_chain:
            mismatch("la foto no está en la cadena", row["photo_id"])
            continue
        event = added[row["photo_id"]]
        data = event["data"]
        # created_at y uploaded_by pueden no venir (los vectores compartidos no los traen)
        extra = (("created_at", "at"), ("uploaded_by", "actor"))
        if any(field in data and not _same(data[field], row[field]) for field in PHOTO_FIELDS) or any(
            key in row and not _same(event.get(source), row[key]) for key, source in extra
        ):
            mismatch("los datos de la foto no coinciden con la cadena", row["photo_id"])

    comments = {}
    for e in _by_type(chain, EventType.COMENTARIO_ANADIDO):
        if not isinstance(e["data"].get("comment_id"), str):
            mismatch("evento COMENTARIO_ANADIDO mal formado", seq=e.get("seq"))
            continue
        comments[e["data"]["comment_id"]] = {
            "comment_id": e["data"]["comment_id"],
            "element_id": e["data"].get("element_id"),
            "user_id": e.get("actor"),
            "text": e["data"].get("text"),
            "created_at": e.get("at"),
        }
    rows = {row["comment_id"]: dict(row) for row in records["comments"]}
    if comments.keys() != rows.keys() or not all(_same(comments[i], rows[i]) for i in rows):
        mismatch("los comentarios no coinciden con la cadena")

    signed: dict[str, Mapping[str, Any]] = {}
    for event in chain:
        if event.get("type") == EventType.FIRMAS_REINICIADAS:
            signed.clear()
        elif event.get("type") == EventType.FIRMADA and isinstance(event.get("data"), Mapping):
            signed[str(event["data"].get("role"))] = event
    roles = sorted(row["role"] for row in records["signatures"])
    if roles != sorted(signed) or not all(_signature_matches(r, signed[r["role"]]) for r in records["signatures"]):
        mismatch("las firmas no coinciden con la cadena")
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
    *,
    sealed: Mapping[str, Any],
    records: Mapping[str, Any],
) -> list[VerifyProblem]:
    """Pasos 1-4 de la verificación. Lista vacía = íntegra.

    photos: (photo_id, sha256_stored) de las fotos no retiradas según la BD.
    disk_sha: photo_id -> SHA-256 del fichero en disco (None si falta).
    sealed: datos del sello que cubre el HMAC (ver seal.seal_mac).
    records: {property_id, kind, photos, comments, signatures} tal como están en las tablas.
    """
    problems = verify_chain(inspection_id, chain)
    problems += _check_closing(inspection_id, chain, rooms, len(photos))
    problems += _check_photos(photos, disk_sha)
    problems += _check_records(chain, records)

    try:
        root = root_hash(inspection_id, len(chain), chain[-1].get("hash") if chain else "", photos)
    except CanonicalError as exc:
        root = None
        problems.append(VerifyProblem(ProblemCode.ROOT_MISMATCH, f"no se puede recalcular la raíz: {exc}"))
    else:
        if root != seal_root:
            problems.append(VerifyProblem(ProblemCode.ROOT_MISMATCH, "la raíz recalculada no coincide con el sello"))
    try:
        if not verify_seal_mac(seal_key, seal_root, sealed, seal_mac):
            problems.append(
                VerifyProblem(
                    ProblemCode.MAC_INVALID, "el HMAC del sello no es válido: raíz, PDF, fecha o datos de la vivienda"
                )
            )
    except CanonicalError as exc:
        problems.append(VerifyProblem(ProblemCode.MAC_INVALID, f"datos del sello no válidos: {exc}"))
    if qr_root is not None and qr_root != (root if root is not None else seal_root):
        problems.append(VerifyProblem(ProblemCode.QR_ROOT_MISMATCH, "la raíz del QR no coincide"))
    return problems
