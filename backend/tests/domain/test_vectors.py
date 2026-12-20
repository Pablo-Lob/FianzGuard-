"""Todos los casos de shared/hash-vectors.json, incluidos los rechazos."""

from __future__ import annotations

import base64
import json

import pytest

from app.domain.canonical import CanonicalError, canonical, canonical_bytes, normalize_text, sha256_hex
from app.domain.chain import build_chain, event_body, event_hash, genesis_hash, verify_chain
from app.domain.seal import name_commit, root_hash, seal_mac, state_digest, verify_seal_mac
from app.domain.verify import verify_inspection
from tests.domain.shared_data import DEMO, VECTORS


def _ids(cases: list[dict], key: str = "name") -> list[str]:
    return [str(case.get(key, i)) for i, case in enumerate(cases)]


def test_vector_file_format() -> None:
    assert VECTORS["format"] == 1


@pytest.mark.parametrize("case", VECTORS["canonical"], ids=_ids(VECTORS["canonical"]))
def test_canonical(case: dict) -> None:
    assert canonical(case["input"]) == case["canonical"]
    assert sha256_hex(canonical_bytes(case["input"])) == case["sha256"]


@pytest.mark.parametrize("case", VECTORS["normalize"], ids=_ids(VECTORS["normalize"]))
def test_normalize(case: dict) -> None:
    assert normalize_text(case["input"]) == case["output"]


@pytest.mark.parametrize("case", VECTORS["invalid"], ids=_ids(VECTORS["invalid"]))
def test_invalid_is_rejected(case: dict) -> None:
    with pytest.raises(CanonicalError):
        canonical(json.loads(case["input_json"]))


@pytest.mark.parametrize("case", VECTORS["genesis"], ids=_ids(VECTORS["genesis"], "inspection_id"))
def test_genesis(case: dict) -> None:
    assert genesis_hash(case["inspection_id"]) == case["hash"]


def test_chain() -> None:
    case = VECTORS["chain"]
    chain = build_chain(case["inspection_id"], case["input"])
    assert len(chain) == len(case["expected"])
    for built, expected in zip(chain, case["expected"], strict=True):
        for key, value in expected.items():
            assert built[key] == value, f"seq {expected['seq']}: {key}"
    assert verify_chain(case["inspection_id"], chain) == []


def test_chain_hashes_link() -> None:
    case = VECTORS["chain"]
    prev = genesis_hash(case["inspection_id"])
    for expected in case["expected"]:
        assert expected["prev_hash"] == prev
        prev = expected["hash"]


def test_state_digest() -> None:
    case = VECTORS["state_digest"]
    assert state_digest(case["inspection_id"], case["rooms"]) == case["expected"]


def test_root() -> None:
    case = VECTORS["root"]
    photos = [tuple(p) for p in case["photos"]]
    assert root_hash(case["inspection_id"], case["event_count"], case["last_event_hash"], photos) == case["expected"]


def test_seal_mac() -> None:
    case = VECTORS["seal_mac"]
    assert seal_mac(case["key"], case["root"], case["sealed"]) == case["expected"]
    assert verify_seal_mac(case["key"], case["root"], case["sealed"], case["expected"])


@pytest.mark.parametrize("case", VECTORS["name_commit"], ids=_ids(VECTORS["name_commit"], "expected"))
def test_name_commit(case: dict) -> None:
    assert name_commit(case["nonce"], case["name"]) == case["expected"]


@pytest.mark.parametrize("case", VECTORS["photo_sha256"], ids=_ids(VECTORS["photo_sha256"], "sha256"))
def test_photo_sha256(case: dict) -> None:
    assert sha256_hex(base64.b64decode(case["base64"])) == case["sha256"]


@pytest.mark.parametrize("case", VECTORS["demo_roots"], ids=_ids(VECTORS["demo_roots"], "inspection_id"))
def test_demo_roots(case: dict) -> None:
    inspection = next(i for i in DEMO["inspections"] if i["id"] == case["inspection_id"])
    events = inspection["events"]
    removed = {e["data"]["photo_id"] for e in events if e["type"] == "FOTO_RETIRADA"}
    photos = [
        (e["data"]["photo_id"], e["data"]["sha256_stored"])
        for e in events
        if e["type"] == "FOTO_ANADIDA" and e["data"]["photo_id"] not in removed
    ]
    assert root_hash(case["inspection_id"], len(events), events[-1]["hash"], photos) == case["root_hash"]


@pytest.mark.parametrize("value", VECTORS["invalid_timestamp"], ids=repr)
def test_invalid_timestamp(value: str) -> None:
    with pytest.raises(CanonicalError):
        event_body("i", 1, "CERRADA", "a", value, {})


@pytest.mark.parametrize("value", VECTORS["invalid_prev_hash"], ids=repr)
def test_invalid_prev_hash(value: str) -> None:
    with pytest.raises(CanonicalError):
        event_hash(value, {})


@pytest.mark.parametrize("value", VECTORS["invalid_nonce"], ids=repr)
def test_invalid_nonce(value: str) -> None:
    with pytest.raises(CanonicalError):
        name_commit(value, "x")


@pytest.mark.parametrize("case", VECTORS["verify"]["cases"], ids=_ids(VECTORS["verify"]["cases"]))
def test_verify_codes(case: dict) -> None:
    args = {**VECTORS["verify"]["base"], **case["override"]}
    args["photos"] = [tuple(p) for p in args["photos"]]
    assert [[p.code, p.seq] for p in verify_inspection(**args)] == case["expected"]
