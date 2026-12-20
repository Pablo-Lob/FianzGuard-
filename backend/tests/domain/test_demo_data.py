"""Las cadenas demo de shared/demo-data.json verifican y el sello de la ENTRADA cuadra."""

from __future__ import annotations

import pytest

from app.domain.canonical import sha256_hex
from app.domain.chain import EventType, verify_chain
from app.domain.seal import name_commit, root_hash, seal_mac, state_digest, verify_seal_mac
from tests.domain.shared_data import DEMO, SHARED_DIR

INSPECTIONS = DEMO["inspections"]
ENTRADA = next(i for i in INSPECTIONS if i["kind"] == "ENTRADA")
PHOTOS_BY_ID = {p["photo_id"]: p for p in DEMO["photos"]}


def _live_photos(events: list[dict]) -> list[tuple[str, str]]:
    removed = {e["data"]["photo_id"] for e in events if e["type"] == EventType.FOTO_RETIRADA}
    return [
        (e["data"]["photo_id"], e["data"]["sha256_stored"])
        for e in events
        if e["type"] == EventType.FOTO_ANADIDA and e["data"]["photo_id"] not in removed
    ]


def test_there_are_two_demo_inspections() -> None:
    assert sorted(i["kind"] for i in INSPECTIONS) == ["ENTRADA", "SALIDA"]


@pytest.mark.parametrize("inspection", INSPECTIONS, ids=[i["kind"] for i in INSPECTIONS])
def test_demo_chain_verifies(inspection: dict) -> None:
    assert verify_chain(inspection["id"], inspection["events"]) == []


@pytest.mark.parametrize("inspection", INSPECTIONS, ids=[i["kind"] for i in INSPECTIONS])
def test_demo_photos_on_disk_match_events(inspection: dict) -> None:
    for photo_id, sha in _live_photos(inspection["events"]):
        photo = PHOTOS_BY_ID[photo_id]
        assert photo["sha256"] == sha
        content = (SHARED_DIR / photo["file"]).read_bytes()
        assert len(content) == photo["size_bytes"]
        assert sha256_hex(content) == sha


def test_entrada_root_matches_seal() -> None:
    seal = ENTRADA["seal"]
    events = ENTRADA["events"]
    assert events[-1]["type"] == EventType.CERRADA
    assert seal["event_count"] == len(events)
    photos = _live_photos(events)
    assert seal["photo_count"] == len(photos) == events[-1]["data"]["photo_count"]
    assert root_hash(ENTRADA["id"], len(events), events[-1]["hash"], photos) == seal["root_hash"]


def test_entrada_state_digest_matches_closing_event() -> None:
    digest = state_digest(ENTRADA["id"], ENTRADA["expected_state"])
    assert digest == ENTRADA["seal"]["state_digest"] == ENTRADA["events"][-1]["data"]["state_digest"]


def test_entrada_demo_mac() -> None:
    seal = ENTRADA["seal"]
    sealed = {"pdf_sha256": "", "sealed_at": seal["sealed_at"], "property": DEMO["property"]}
    assert seal_mac(DEMO["seal_key_demo"], seal["root_hash"], sealed) == seal["root_mac_demo"]
    assert verify_seal_mac(DEMO["seal_key_demo"], seal["root_hash"], sealed, seal["root_mac_demo"])


def test_entrada_signatures_open_name_commits() -> None:
    signed = {e["data"]["role"]: e["data"]["name_commit"] for e in ENTRADA["events"] if e["type"] == EventType.FIRMADA}
    assert set(signed) == {s["role"] for s in ENTRADA["signatures"]}
    for signature in ENTRADA["signatures"]:
        assert name_commit(signature["nonce"], signature["full_name"]) == signed[signature["role"]]


def test_salida_is_unsealed_draft() -> None:
    salida = next(i for i in INSPECTIONS if i["kind"] == "SALIDA")
    assert salida["seal"] is None
    assert salida["based_on"] == ENTRADA["id"]
    assert all(e["type"] != EventType.CERRADA for e in salida["events"])
