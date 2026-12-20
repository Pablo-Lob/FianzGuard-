"""Propiedades del dominio con Hypothesis y test diferencial contra shared/tools/fg_reference.py."""

from __future__ import annotations

import copy
import hashlib
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from app.domain.canonical import MAX_SAFE_INT, canonical, normalize_text, sha256_hex
from app.domain.chain import EventType, ProblemCode, build_chain, event_body, event_hash, genesis_hash, verify_chain
from app.domain.seal import name_commit, root_hash, root_mac, state_digest
from app.domain.verify import live_photos, verify_inspection
from tests.domain.shared_data import load_reference

ref = load_reference()

settings.register_profile("fg", deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.load_profile("fg")

SEAL_KEY = "clave-de-prueba-propiedades"
EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
CHAIN_FIELDS = ["v", "inspection_id", "seq", "type", "actor", "at", "data", "canonical", "prev_hash", "hash"]


def _allowed(ch: str) -> bool:
    cp = ord(ch)
    return ch == "\n" or not (cp < 0x20 or cp == 0x7F)


valid_text = st.text(st.characters(exclude_categories=("Cs",)).filter(_allowed), max_size=12).map(
    lambda s: unicodedata.normalize("NFC", s)
)
keys = st.from_regex(r"[a-z][a-z0-9_]{0,6}", fullmatch=True)
safe_ints = st.integers(-MAX_SAFE_INT, MAX_SAFE_INT)
json_values = st.recursive(
    st.none() | st.booleans() | safe_ints | valid_text,
    lambda children: st.lists(children, max_size=3) | st.dictionaries(keys, children, max_size=3),
    max_leaves=12,
)
json_objects = st.dictionaries(keys, json_values, max_size=4)
# La referencia usa re.match con "$", que admite "\n" final en claves; ver test de divergencias.
ref_keys = st.text(max_size=4).filter(lambda k: not k.endswith("\n"))
any_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=6),
    lambda children: st.lists(children, max_size=3) | st.dictionaries(ref_keys, children, max_size=3),
    max_leaves=10,
)
uuids = st.uuids().map(str)
hex64 = st.binary(min_size=32, max_size=32).map(bytes.hex)


def _ts(ms: int) -> str:
    return (EPOCH + timedelta(milliseconds=ms)).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


@st.composite
def raw_events(draw: st.DrawFn, min_size: int = 1, max_size: int = 6) -> list[dict]:
    offsets = sorted(draw(st.lists(st.integers(0, 10**9), min_size=min_size, max_size=max_size)))
    return [
        {
            "type": draw(st.sampled_from(list(EventType))).value,
            "actor": draw(uuids),
            "at": _ts(ms),
            "data": draw(json_objects),
        }
        for ms in offsets
    ]


def _outcome(fn: Any, *args: Any) -> tuple[str, Any]:
    """Resultado o rechazo explícito (ValueError/CanonicalError) para comparar dos implementaciones."""
    try:
        return ("ok", fn(*args))
    except ValueError as exc:
        return ("rechazo", type(exc).__name__ == "CanonicalError")


def _different_char(draw: st.DrawFn, old: str | None) -> str:
    return draw(st.characters().filter(lambda c: c != old))


def mutate(draw: st.DrawFn, value: Any) -> Any:
    """Devuelve una copia de `value` con exactamente un cambio en un punto elegido por Hypothesis."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + draw(st.integers(1, 1000)) * draw(st.sampled_from([-1, 1]))
    if value is None:
        return 0
    if isinstance(value, str):
        if not value:
            return _different_char(draw, None)
        pos = draw(st.integers(0, len(value) - 1))
        return value[:pos] + _different_char(draw, value[pos]) + value[pos + 1 :]
    if isinstance(value, list):
        if not value:
            return [0]
        pos = draw(st.integers(0, len(value) - 1))
        return [*value[:pos], mutate(draw, value[pos]), *value[pos + 1 :]]
    assert isinstance(value, dict)
    if not value:
        return {"x": 0}
    key = draw(st.sampled_from(sorted(value)))
    return {**value, key: mutate(draw, value[key])}


# --- Determinismo -----------------------------------------------------------------------------


@given(json_values)
def test_same_input_same_canonical_and_hash(value: Any) -> None:
    clone = copy.deepcopy(value)
    assert canonical(value) == canonical(clone)
    assert sha256_hex(canonical(value).encode()) == sha256_hex(canonical(clone).encode())


@given(json_objects)
def test_key_insertion_order_is_irrelevant(obj: dict) -> None:
    assert canonical(obj) == canonical(dict(reversed(list(obj.items()))))


@given(uuids, raw_events())
def test_same_events_same_chain(inspection_id: str, events: list[dict]) -> None:
    assert build_chain(inspection_id, events) == build_chain(inspection_id, copy.deepcopy(events))


# --- Diferencial contra la referencia ---------------------------------------------------------


@given(st.text(max_size=20))
def test_normalize_text_matches_reference(text: str) -> None:
    assert _outcome(normalize_text, text) == _outcome(ref.normalize_text, text)


@given(any_values)
def test_canonical_matches_reference_including_rejections(value: Any) -> None:
    assert _outcome(canonical, value) == _outcome(ref.canonical, value)


@given(json_values)
def test_canonical_matches_reference_valid(value: Any) -> None:
    assert canonical(value) == ref.canonical(value)


@given(uuids, raw_events())
def test_chain_matches_reference(inspection_id: str, events: list[dict]) -> None:
    ours = build_chain(inspection_id, events)
    assert ours == ref.build_chain(inspection_id, events)
    assert genesis_hash(inspection_id) == ref.genesis_hash(inspection_id)
    assert verify_chain(inspection_id, ours) == []
    assert ref.verify_chain(inspection_id, ours) is True


@st.composite
def room_lists(draw: st.DrawFn) -> list[dict]:
    positions = draw(st.lists(st.integers(1, 50), unique=True, max_size=3))
    rooms = []
    for position in positions:
        element_positions = draw(st.lists(st.integers(1, 50), unique=True, max_size=3))
        rooms.append(
            {
                "room_id": draw(uuids),
                "name": draw(valid_text),
                "position": position,
                "elements": [
                    {
                        "element_id": draw(uuids),
                        "name": draw(valid_text),
                        "position": ep,
                        "status": draw(st.sampled_from([None, "BUENO", "DESGASTE_NORMAL", "DANADO", "FALTA"])),
                        "note": draw(valid_text),
                        "photo_ids": draw(st.lists(uuids, max_size=3)),
                    }
                    for ep in element_positions
                ],
            }
        )
    return rooms


@given(uuids, room_lists())
def test_state_digest_matches_reference(inspection_id: str, rooms: list[dict]) -> None:
    assert state_digest(inspection_id, rooms) == ref.state_digest(inspection_id, rooms)


@given(uuids, st.integers(1, 10**6), hex64, st.lists(st.tuples(uuids, hex64), max_size=5))
def test_root_matches_reference(inspection_id: str, count: int, last: str, photos: list[tuple[str, str]]) -> None:
    assert root_hash(inspection_id, count, last, photos) == ref.root_hash(inspection_id, count, last, photos)


@given(st.text(min_size=1, max_size=20), hex64)
def test_root_mac_matches_reference(key: str, root: str) -> None:
    assert _outcome(root_mac, key, root) == _outcome(ref.root_mac, key, root)


@given(st.binary(min_size=16, max_size=16), st.text(max_size=20))
def test_name_commit_matches_reference(nonce: bytes, name: str) -> None:
    assert _outcome(name_commit, nonce.hex(), name) == _outcome(ref.name_commit, nonce.hex(), name)


# --- Manipulación -----------------------------------------------------------------------------


@given(uuids, raw_events(), st.data())
def test_any_change_in_any_event_field_fails(inspection_id: str, events: list[dict], data: st.DataObject) -> None:
    chain = build_chain(inspection_id, events)
    index = data.draw(st.integers(0, len(chain) - 1))
    field = data.draw(st.sampled_from(CHAIN_FIELDS))
    chain[index] = {**chain[index], field: mutate(data.draw, chain[index][field])}
    problems = verify_chain(inspection_id, chain)
    assert problems
    assert all(p.seq is not None and p.seq >= index + 1 for p in problems)


@given(uuids, raw_events(min_size=2), st.data())
def test_reordering_fails(inspection_id: str, events: list[dict], data: st.DataObject) -> None:
    chain = build_chain(inspection_id, events)
    i, j = data.draw(st.lists(st.integers(0, len(chain) - 1), min_size=2, max_size=2, unique=True))
    chain[i], chain[j] = chain[j], chain[i]
    codes = {p.code for p in verify_chain(inspection_id, chain)}
    assert ProblemCode.SEQ_GAP in codes


@given(uuids, raw_events(min_size=2), st.data())
def test_seq_gap_fails(inspection_id: str, events: list[dict], data: st.DataObject) -> None:
    chain = build_chain(inspection_id, events)
    del chain[data.draw(st.integers(0, len(chain) - 2))]
    codes = {p.code for p in verify_chain(inspection_id, chain)}
    assert {ProblemCode.SEQ_GAP, ProblemCode.CHAIN_BROKEN} <= codes


@st.composite
def sealed_inspections(draw: st.DrawFn) -> dict:
    inspection_id = draw(uuids)
    rooms = draw(room_lists())
    contents = draw(st.lists(st.binary(min_size=1, max_size=64), max_size=4))
    photos = [(draw(uuids), content) for content in contents]
    actor = draw(uuids)
    events = [{"type": "INSPECCION_CREADA", "actor": actor, "at": _ts(0), "data": {"kind": "ENTRADA"}}]
    for n, (photo_id, content) in enumerate(photos, start=1):
        sha = hashlib.sha256(content).hexdigest()
        events.append(
            {
                "type": "FOTO_ANADIDA",
                "actor": actor,
                "at": _ts(n * 1000),
                "data": {"photo_id": photo_id, "sha256_original": sha, "sha256_stored": sha},
            }
        )
    closing = {"state_digest": state_digest(inspection_id, rooms), "photo_count": len(photos)}
    events.append({"type": "CERRADA", "actor": actor, "at": _ts(10**6), "data": closing})
    chain = build_chain(inspection_id, events)
    stored = live_photos(chain)
    root = root_hash(inspection_id, len(chain), chain[-1]["hash"], stored)
    return {
        "inspection_id": inspection_id,
        "chain": chain,
        "rooms": rooms,
        "photos": stored,
        "files": dict(photos),
        "root": root,
        "mac": root_mac(SEAL_KEY, root),
    }


def _verify(insp: dict, **overrides: Any) -> set[ProblemCode]:
    args = {
        "inspection_id": insp["inspection_id"],
        "chain": insp["chain"],
        "rooms": insp["rooms"],
        "photos": insp["photos"],
        "disk_sha": {pid: hashlib.sha256(content).hexdigest() for pid, content in insp["files"].items()},
        "seal_root": insp["root"],
        "seal_mac": insp["mac"],
        "seal_key": SEAL_KEY,
        "qr_root": insp["root"],
    }
    args.update(overrides)
    return {p.code for p in verify_inspection(**args)}


@given(sealed_inspections())
def test_intact_inspection_verifies(insp: dict) -> None:
    assert _verify(insp) == set()


@given(sealed_inspections(), st.data())
def test_any_byte_change_in_any_photo_fails(insp: dict, data: st.DataObject) -> None:
    assume(insp["files"])
    photo_id = data.draw(st.sampled_from(sorted(insp["files"])))
    content = bytearray(insp["files"][photo_id])
    pos = data.draw(st.integers(0, len(content) - 1))
    content[pos] ^= data.draw(st.integers(1, 255))
    files = {**insp["files"], photo_id: bytes(content)}
    assert ProblemCode.PHOTO_HASH in _verify(
        insp, disk_sha={k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    )


@given(sealed_inspections(), st.data())
def test_any_change_in_sealed_event_fails(insp: dict, data: st.DataObject) -> None:
    chain = [dict(e) for e in insp["chain"]]
    index = data.draw(st.integers(0, len(chain) - 1))
    field = data.draw(st.sampled_from(CHAIN_FIELDS))
    chain[index][field] = mutate(data.draw, chain[index][field])
    assert _verify(insp, chain=chain)


def _leaf_paths(value: Any, path: tuple = ()) -> list[tuple]:
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _leaf_paths(v, (*path, k))]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in _leaf_paths(v, (*path, i))]
    return [path] if isinstance(value, str | int) else []


@given(sealed_inspections(), st.data())
def test_any_change_in_state_tables_fails(insp: dict, data: st.DataObject) -> None:
    paths = _leaf_paths(insp["rooms"])
    assume(paths)
    path = data.draw(st.sampled_from(paths))
    rooms = copy.deepcopy(insp["rooms"])
    target = rooms
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = mutate(data.draw, target[path[-1]])
    assert ProblemCode.STATE_DIGEST in _verify(insp, rooms=rooms)


@given(sealed_inspections(), st.data())
def test_truncation_changes_root(insp: dict, data: st.DataObject) -> None:
    cut = data.draw(st.integers(1, len(insp["chain"]) - 1))
    truncated = insp["chain"][:cut]
    assert verify_chain(insp["inspection_id"], truncated) == []
    assert ProblemCode.ROOT_MISMATCH in _verify(insp, chain=truncated)
    assert root_hash(insp["inspection_id"], cut, truncated[-1]["hash"], insp["photos"]) != insp["root"]


@given(sealed_inspections(), st.data())
def test_rewritten_seal_without_key_fails_mac(insp: dict, data: st.DataObject) -> None:
    forged_root = data.draw(hex64.filter(lambda h: h != insp["root"]))
    codes = _verify(insp, seal_root=forged_root, qr_root=None)
    assert {ProblemCode.ROOT_MISMATCH, ProblemCode.MAC_INVALID} <= codes


# --- Divergencias conocidas con la referencia (más estricta aquí) -----------------------------


def test_trailing_newline_timestamp_rejected_here_but_accepted_by_reference() -> None:
    """`re.match` con `$` admite un salto de línea final; aquí se usa fullmatch."""
    at = "2026-12-20T09:00:00.000Z\n"
    assert ref.event_body("i", 1, "CERRADA", "a", at, {})["at"] == at
    assert _outcome(event_body, "i", 1, "CERRADA", "a", at, {}) == ("rechazo", True)


def test_trailing_newline_prev_hash_rejected_here_but_accepted_by_reference() -> None:
    prev = "0" * 64 + "\n"
    assert len(ref.event_hash(prev, {})) == 64
    assert _outcome(event_hash, prev, {}) == ("rechazo", True)


def test_trailing_newline_key_rejected_here_but_accepted_by_reference() -> None:
    value = {"a\n": 1}
    assert ref.canonical(value) == '{"a\\n":1}'
    assert _outcome(canonical, value) == ("rechazo", True)
