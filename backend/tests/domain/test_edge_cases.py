"""Casos límite y rutas de rechazo del dominio."""

from __future__ import annotations

import hashlib

import pytest

from app.domain.canonical import CanonicalError, canonical, normalize_text
from app.domain.chain import ProblemCode, build_chain, genesis_hash, verify_chain
from app.domain.seal import name_commit, root_hash, seal_mac, state_digest, verify_seal_mac
from app.domain.verify import live_photos, verify_inspection

INSPECTION_ID = "6f9a3c2e-8d41-4b7a-9e15-2c7d0b4a1f88"
ACTOR = "1d2c3b4a-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
KEY = "clave"
SHA_A = hashlib.sha256(b"a").hexdigest()
SHA_B = hashlib.sha256(b"b").hexdigest()


def _event(type_: str, at: str, data: dict) -> dict:
    return {"type": type_, "actor": ACTOR, "at": at, "data": data}


SEALED = {
    "pdf_sha256": "",
    "sealed_at": "2026-12-20T09:04:00.000Z",
    "property": {"address": "Calle 1", "reference": "Piso", "contract_start": "2026-01-01", "deposit_cents": 1},
}
EMPTY_RECORDS = {"property_id": "", "kind": "", "photos": [], "comments": [], "signatures": []}


def _sealed(rooms: list | None = None) -> dict:
    rooms = rooms or []
    events = [
        _event("INSPECCION_CREADA", "2026-12-20T09:00:00.000Z", {}),
        _event("FOTO_ANADIDA", "2026-12-20T09:01:00.000Z", {"photo_id": "p1", "sha256_stored": SHA_A}),
        _event("FOTO_ANADIDA", "2026-12-20T09:02:00.000Z", {"photo_id": "p2", "sha256_stored": SHA_B}),
        _event("FOTO_RETIRADA", "2026-12-20T09:03:00.000Z", {"photo_id": "p2"}),
        _event(
            "CERRADA",
            "2026-12-20T09:04:00.000Z",
            {"state_digest": state_digest(INSPECTION_ID, rooms), "photo_count": 1},
        ),
    ]
    chain = build_chain(INSPECTION_ID, events)
    photos = live_photos(chain)
    root = root_hash(INSPECTION_ID, len(chain), chain[-1]["hash"], photos)
    return {
        "inspection_id": INSPECTION_ID,
        "chain": chain,
        "rooms": rooms,
        "photos": photos,
        "disk_sha": {"p1": SHA_A},
        "seal_root": root,
        "seal_mac": seal_mac(KEY, root, SEALED),
        "seal_key": KEY,
        "sealed": SEALED,
        "records": EMPTY_RECORDS,
    }


def _codes(**overrides: object) -> list[ProblemCode]:
    args = {**_sealed(), **overrides}
    return [p.code for p in verify_inspection(**args)]


def test_normalize_text_rejects_non_strings() -> None:
    with pytest.raises(CanonicalError):
        normalize_text(b"bytes")  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [(1, 2), {1, 2}, b"x", {"a": object()}, float("nan")])
def test_canonical_rejects_unsupported_types(value: object) -> None:
    with pytest.raises(CanonicalError):
        canonical(value)


def test_live_photos_excludes_removed() -> None:
    assert live_photos(_sealed()["chain"]) == [("p1", SHA_A)]


def test_intact_fixture_verifies_with_qr() -> None:
    sealed = _sealed()
    assert verify_inspection(**sealed, qr_root=sealed["seal_root"]) == []


def test_qr_root_mismatch() -> None:
    assert _codes(qr_root=SHA_B) == [ProblemCode.QR_ROOT_MISMATCH]


def test_missing_photo_file() -> None:
    assert _codes(disk_sha={}) == [ProblemCode.PHOTO_MISSING]


def test_photo_count_mismatch() -> None:
    sealed = _sealed()
    codes = _codes(photos=[*sealed["photos"], ("p3", SHA_B)], disk_sha={"p1": SHA_A, "p3": SHA_B})
    assert ProblemCode.PHOTO_COUNT in codes
    assert ProblemCode.ROOT_MISMATCH in codes


def test_non_canonical_state_is_reported() -> None:
    rooms = [{"room_id": "r", "name": "Bano", "position": 1, "elements": []}]
    sealed = _sealed(rooms)
    broken = [{**rooms[0], "name": "Ban\u0303o"}]
    codes = [p.code for p in verify_inspection(**{**sealed, "rooms": broken})]
    assert codes == [ProblemCode.STATE_DIGEST]


def test_chain_not_ending_in_closing_event() -> None:
    chain = _sealed()["chain"][:-1]
    assert ProblemCode.CHAIN_BROKEN in _codes(chain=chain)


def test_empty_chain() -> None:
    assert verify_chain(INSPECTION_ID, []) == []
    codes = _codes(chain=[])
    assert ProblemCode.CHAIN_BROKEN in codes
    assert ProblemCode.ROOT_MISMATCH in codes


def test_invalid_seal_root_is_mac_invalid() -> None:
    codes = _codes(seal_root="no-hex", qr_root=None)
    assert codes == [ProblemCode.ROOT_MISMATCH, ProblemCode.MAC_INVALID]


def test_wrong_key_is_mac_invalid() -> None:
    assert _codes(seal_key="otra") == [ProblemCode.MAC_INVALID]


def test_verify_chain_data_not_object_and_invalid_stored_hash() -> None:
    chain = build_chain(INSPECTION_ID, [_event("INSPECCION_CREADA", "2026-12-20T09:00:00.000Z", {})] * 2)
    chain[0] = {**chain[0], "data": [], "hash": "roto"}
    problems = verify_chain(INSPECTION_ID, chain)
    assert [(p.code, p.seq) for p in problems] == [
        (ProblemCode.EVENT_HASH, 1),
        (ProblemCode.CHAIN_BROKEN, 2),
        (ProblemCode.EVENT_HASH, 2),
    ]


def test_verify_chain_invalid_stored_hash_falls_back_to_recomputed() -> None:
    chain = build_chain(INSPECTION_ID, [_event("INSPECCION_CREADA", "2026-12-20T09:00:00.000Z", {})] * 2)
    chain[0] = {**chain[0], "hash": None}
    problems = verify_chain(INSPECTION_ID, chain)
    assert [(p.code, p.seq) for p in problems] == [(ProblemCode.EVENT_HASH, 1)]


def test_time_order_and_bool_seq() -> None:
    chain = build_chain(
        INSPECTION_ID,
        [_event("A", "2026-12-20T09:00:00.000Z", {}), _event("B", "2026-12-20T08:00:00.000Z", {})],
    )
    assert [p.code for p in verify_chain(INSPECTION_ID, chain)] == [ProblemCode.TIME_ORDER]
    chain[0] = {**chain[0], "seq": True}
    assert ProblemCode.SEQ_GAP in {p.code for p in verify_chain(INSPECTION_ID, chain)}


def test_genesis_depends_on_inspection() -> None:
    assert genesis_hash("a") != genesis_hash("b")


@pytest.mark.parametrize(
    ("last", "photos"),
    [("x" * 64, []), (SHA_A.upper(), []), (SHA_A, [("p", "no-hex")])],
)
def test_root_hash_rejects_bad_hashes(last: str, photos: list) -> None:
    with pytest.raises(CanonicalError):
        root_hash(INSPECTION_ID, 1, last, photos)


def test_seal_mac_rejects_empty_key_and_bad_root() -> None:
    with pytest.raises(ValueError, match="vacía"):
        seal_mac("", SHA_A, SEALED)
    with pytest.raises(CanonicalError):
        seal_mac(KEY, "abc", SEALED)


@pytest.mark.parametrize("mac", [None, "ñ", "0" * 64])
def test_verify_seal_mac_rejects(mac: object) -> None:
    assert verify_seal_mac(KEY, SHA_A, SEALED, mac) is False  # type: ignore[arg-type]


@pytest.mark.parametrize("nonce", ["zz" * 16, "00" * 15, "00" * 17])
def test_name_commit_rejects_bad_nonce(nonce: str) -> None:
    with pytest.raises(CanonicalError):
        name_commit(nonce, "Lucía")


# --- Endurecimiento de la verificación (R1, R3, R4, R5) ---------------------------------------------------------


def _verify_events(events: list[dict], records: dict | None = None, mutate=None) -> list:
    """Verifica una cadena re-hasheada con un sello coherente con ella (como haría quien reescribe la cadena)."""
    chain = build_chain(INSPECTION_ID, events)
    if mutate is not None:
        mutate(chain)
    pairs = live_photos(chain)
    root = root_hash(INSPECTION_ID, len(chain), chain[-1]["hash"], pairs)
    return verify_inspection(
        INSPECTION_ID,
        chain,
        [],
        pairs,
        {photo_id: sha for photo_id, sha in pairs},
        root,
        seal_mac(KEY, root, SEALED),
        KEY,
        None,
        sealed=SEALED,
        records=records or EMPTY_RECORDS,
    )


def _closing(at: str = "2026-12-20T09:04:00.000Z", photos: int = 1) -> dict:
    return _event("CERRADA", at, {"state_digest": state_digest(INSPECTION_ID, []), "photo_count": photos})


PHOTO_EVENT = _event("FOTO_ANADIDA", "2026-12-20T09:01:00.000Z", {"photo_id": "p1", "sha256_stored": SHA_A})


def test_two_closing_events_are_a_broken_chain() -> None:
    events = [_event("INSPECCION_CREADA", "2026-12-20T09:00:00.000Z", {}), PHOTO_EVENT]
    problems = _verify_events([*events, _closing("2026-12-20T09:02:00.000Z"), _closing()])
    assert [(p.code, p.detail) for p in problems] == [(ProblemCode.CHAIN_BROKEN, "hay más de un evento CERRADA")]


def test_two_closing_events_with_a_trailing_event_report_both_problems() -> None:
    events = [
        _closing("2026-12-20T09:02:00.000Z"),
        _closing(),
        _event("FIRMAS_REINICIADAS", "2026-12-20T09:05:00.000Z", {}),
    ]
    details = [p.detail for p in _verify_events(events) if p.code == ProblemCode.CHAIN_BROKEN]
    assert details == ["hay más de un evento CERRADA", "la cadena no termina en un evento CERRADA"]


def _photo_records(**extra: object) -> dict:
    return {**EMPTY_RECORDS, "photos": [{"photo_id": "p1", **extra}]}


def test_photo_created_at_and_uploaded_by_must_match_the_event() -> None:
    events = [PHOTO_EVENT, _closing()]
    assert _verify_events(events, _photo_records()) == []  # sin las claves no se comprueba
    ok = _photo_records(created_at=PHOTO_EVENT["at"], uploaded_by=ACTOR)
    assert _verify_events(events, ok) == []
    for extra in ({"created_at": "2020-01-01T00:00:00.000Z"}, {"uploaded_by": "otro-usuario"}):
        problems = _verify_events(events, _photo_records(**extra))
        assert [(p.code, p.detail, p.photo_id) for p in problems] == [
            (ProblemCode.STATE_DIGEST, "los datos de la foto no coinciden con la cadena", "p1")
        ]


def test_live_photo_missing_from_the_chain_is_reported_once() -> None:
    records = {**EMPTY_RECORDS, "photos": [{"photo_id": "p1"}, {"photo_id": "p9", "created_at": "x"}]}
    problems = _verify_events([PHOTO_EVENT, _closing()], records)
    assert [(p.code, p.detail, p.photo_id) for p in problems] == [
        (ProblemCode.STATE_DIGEST, "la foto no está en la cadena", "p9")
    ]


@pytest.mark.parametrize(
    "data",
    [
        {"photo_id": ["p1"], "sha256_stored": SHA_A},
        {"photo_id": {"a": 1}, "sha256_stored": SHA_A},
        {"sha256_stored": SHA_A},
        {"photo_id": "p1"},
        {"photo_id": "p1", "sha256_stored": ["x"]},
    ],
)
def test_malformed_photo_event_never_raises(data: dict) -> None:
    problems = _verify_events([_event("FOTO_ANADIDA", PHOTO_EVENT["at"], data), _closing(photos=0)])
    assert [p.code for p in problems] == [ProblemCode.STATE_DIGEST]
    assert problems[0].detail == "evento FOTO_ANADIDA mal formado"


def test_unhashable_ids_in_other_events_never_raise() -> None:
    events = [
        _event("FOTO_RETIRADA", "2026-12-20T09:00:00.000Z", {"photo_id": ["p1"]}),
        _event("COMENTARIO_ANADIDO", "2026-12-20T09:00:30.000Z", {"comment_id": ["c1"], "text": "x"}),
        _closing(photos=0),
    ]
    problems = _verify_events(events)
    assert [p.detail for p in problems] == ["evento COMENTARIO_ANADIDO mal formado"]


@pytest.mark.parametrize("bad", [[], "texto", None, 3])
def test_event_data_that_is_not_an_object_never_raises(bad: object) -> None:
    def corrupt(chain: list[dict]) -> None:
        for event in chain:
            if event["type"] in ("FOTO_ANADIDA", "FOTO_RETIRADA", "COMENTARIO_ANADIDO"):
                event["data"] = bad

    events = [
        PHOTO_EVENT,
        _event("FOTO_RETIRADA", "2026-12-20T09:02:00.000Z", {"photo_id": "p1"}),
        _event("COMENTARIO_ANADIDO", "2026-12-20T09:03:00.000Z", {"comment_id": "c1", "text": "x"}),
        _closing(photos=0),
    ]
    codes = {p.code for p in _verify_events(events, mutate=corrupt)}
    assert ProblemCode.EVENT_HASH in codes
