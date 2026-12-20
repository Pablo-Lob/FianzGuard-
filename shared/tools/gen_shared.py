"""Genera shared/hash-vectors.json, shared/demo-data.json y shared/demo-photos/*.png.

Uso (desde la raíz del repo):  python shared/tools/gen_shared.py
Solo usa la biblioteca estándar. Los resultados son deterministas.
"""

from __future__ import annotations

import base64
import json
import struct
import sys
import uuid
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fg_reference as fg  # noqa: E402

SHARED = Path(__file__).resolve().parent.parent
NS = uuid.NAMESPACE_URL
DEMO_SEAL_KEY = "demo-seal-key-solo-para-modo-demo"


def did(label: str) -> str:
    return str(uuid.uuid5(NS, "fianzaguard-demo:" + label))


# ---------------------------------------------------------------- fotos demo


def png_bytes(width: int, height: int, seed: int, damaged: bool) -> bytes:
    base = [(196, 180, 160), (170, 190, 200), (200, 200, 185), (185, 170, 190), (160, 180, 160)][seed % 5]
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            shade = (x * 3 + y * 2 + seed * 17) % 24
            r, g, b = (max(0, c - shade) for c in base)
            if y > height * 2 // 3:
                r, g, b = r - 40, g - 40, b - 45
            if damaged and abs((x - width // 4) - (y - height // 5) * 1.3) < 4 and width // 4 < x < width * 3 // 4:
                r, g, b = 40, 30, 25
            rows += bytes((max(0, r), max(0, g), max(0, b)))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")


# ---------------------------------------------------------------- plantillas


def rooms_from_template(prefix: str, template_key: str) -> list[dict]:
    t = json.loads((SHARED / "templates.json").read_text(encoding="utf-8"))
    tpl = next(x for x in t["templates"] if x["key"] == template_key)
    counters: dict[str, int] = {}
    rooms = []
    for pos, rkey in enumerate(tpl["rooms"], start=1):
        rt = t["room_types"][rkey]
        counters[rkey] = counters.get(rkey, 0) + 1
        name = rt["name"]["es"] + (f" {counters[rkey]}" if rt.get("numbered") else "")
        rid = did(f"{prefix}:room:{pos}")
        rooms.append(
            {
                "room_id": rid,
                "template_key": rkey,
                "name": name,
                "position": pos,
                "elements": [
                    {"element_id": did(f"{prefix}:room:{pos}:el:{e['key']}"), "name": e["name"]["es"], "position": epos}
                    for epos, e in enumerate(rt["elements"], start=1)
                ],
            }
        )
    return rooms


def project(created: dict, events: list[dict]) -> list[dict]:
    """Proyección de referencia: reproduce el estado final a partir de los eventos."""
    rooms = [
        {**r, "elements": [{**e, "status": None, "note": "", "photo_ids": []} for e in r["elements"]]}
        for r in created["rooms"]
    ]
    by_el = {e["element_id"]: e for r in rooms for e in r["elements"]}
    for ev in events:
        d = ev["data"]
        if ev["type"] == "ELEMENTO_ACTUALIZADO":
            by_el[d["element_id"]]["status"] = d["status"]
            by_el[d["element_id"]]["note"] = d["note"]
        elif ev["type"] == "FOTO_ANADIDA":
            by_el[d["element_id"]]["photo_ids"].append(d["photo_id"])
        elif ev["type"] == "FOTO_RETIRADA":
            for e in by_el.values():
                if d["photo_id"] in e["photo_ids"]:
                    e["photo_ids"].remove(d["photo_id"])
    return [
        {
            "room_id": r["room_id"],
            "name": r["name"],
            "position": r["position"],
            "elements": [
                {k: e[k] for k in ("element_id", "name", "position", "status", "note", "photo_ids")}
                for e in r["elements"]
            ],
        }
        for r in rooms
    ]


def find_el(rooms: list[dict], room_pos: int, el_name: str) -> str:
    room = next(r for r in rooms if r["position"] == room_pos)
    return next(e["element_id"] for e in room["elements"] if e["name"] == el_name)


# ---------------------------------------------------------------- demo


def build_demo() -> dict:
    tenant, landlord = did("user:inquilina"), did("user:casero")
    prop = did("property:lavapies")
    entry, exit_ = did("inspection:entrada"), did("inspection:salida")
    photos_dir = SHARED / "demo-photos"
    photos_dir.mkdir(exist_ok=True)
    photos: list[dict] = []

    def add_photo(label: str, seed: int, damaged: bool) -> dict:
        data = png_bytes(480, 360, seed, damaged)
        rel = f"demo-photos/{label}.png"
        (SHARED / rel).write_bytes(data)
        p = {
            "photo_id": did(f"photo:{label}"),
            "file": rel,
            "mime": "image/png",
            "width": 480,
            "height": 360,
            "size_bytes": len(data),
            "sha256": fg.sha256_hex(data),
        }
        photos.append(p)
        return p

    def photo_event(p: dict, element_id: str, actor: str, at: str) -> dict:
        return {
            "type": "FOTO_ANADIDA",
            "actor": actor,
            "at": at,
            "data": {
                "photo_id": p["photo_id"],
                "element_id": element_id,
                "sha256_original": p["sha256"],
                "sha256_stored": p["sha256"],
                "width": p["width"],
                "height": p["height"],
                "size_bytes": p["size_bytes"],
                "mime": p["mime"],
            },
        }

    def ts(day: str, minute: int) -> str:
        return f"{day}T{10 + minute // 60:02d}:{minute % 60:02d}:00.000Z"

    # ---- ENTRADA (cerrada y sellada)
    e_rooms = rooms_from_template("entrada", "piso_estandar")
    e_events: list[dict] = [
        {
            "type": "INSPECCION_CREADA",
            "actor": landlord,
            "at": ts("2025-09-01", 0),
            "data": {"property_id": prop, "kind": "ENTRADA", "based_on": None, "template_key": "piso_estandar", "rooms": e_rooms},
        }
    ]
    wear_notes = {
        (2, "Grifos"): "Cal en el grifo del lavabo.",
        (4, "Suelo"): "Pequeñas rozaduras junto a la puerta del balcón.",
    }
    minute = 1
    for r in e_rooms:
        for e in r["elements"]:
            note = wear_notes.get((r["position"], e["name"]), "")
            status = "DESGASTE_NORMAL" if note else "BUENO"
            e_events.append(
                {"type": "ELEMENTO_ACTUALIZADO", "actor": tenant, "at": ts("2025-09-01", minute),
                 "data": {"element_id": e["element_id"], "status": status, "note": note}}
            )
            minute += 1
    entry_photo_specs = [("entrada-encimera", 1, "Encimera", 0), ("entrada-sanitarios", 2, "Sanitarios", 1),
                         ("entrada-dormitorio-paredes", 3, "Paredes", 2), ("entrada-sofa", 4, "Sofá", 3),
                         ("entrada-salon-suelo", 4, "Suelo", 4)]
    for label, rpos, name, seed in entry_photo_specs:
        e_events.append(photo_event(add_photo(label, seed, False), find_el(e_rooms, rpos, name), tenant, ts("2025-09-01", minute)))
        minute += 1

    tenant_sig = {"role": "INQUILINO", "user_id": tenant, "full_name": "Lucía Martín Gómez",
                  "nonce": "0f1e2d3c4b5a69788796a5b4c3d2e1f0", "signed_at": ts("2025-09-01", minute)}
    landlord_sig = {"role": "CASERO", "user_id": landlord, "full_name": "Andrés Ruiz Peña",
                    "nonce": "a1b2c3d4e5f60718293a4b5c6d7e8f90", "signed_at": ts("2025-09-01", minute + 5)}
    for sig, actor in ((tenant_sig, tenant), (landlord_sig, landlord)):
        e_events.append(
            {"type": "FIRMADA", "actor": actor, "at": sig["signed_at"],
             "data": {"role": sig["role"], "name_commit": fg.name_commit(sig["nonce"], sig["full_name"]),
                      "accepted": True, "drawn_sha256": None}}
        )
    e_state = project(e_events[0]["data"], e_events[1:])
    e_photo_count = sum(len(e["photo_ids"]) for r in e_state for e in r["elements"])
    e_events.append(
        {"type": "CERRADA", "actor": landlord, "at": ts("2025-09-01", minute + 6),
         "data": {"state_digest": fg.state_digest(entry, e_state), "photo_count": e_photo_count}}
    )
    e_chain = fg.build_chain(entry, e_events)
    e_photos = [(ev["data"]["photo_id"], ev["data"]["sha256_stored"]) for ev in e_chain if ev["type"] == "FOTO_ANADIDA"]
    e_root = fg.root_hash(entry, len(e_chain), e_chain[-1]["hash"], e_photos)

    # ---- SALIDA (borrador con 3 daños, sin firmar)
    x_rooms = rooms_from_template("salida", "piso_estandar")
    x_events: list[dict] = [
        {"type": "INSPECCION_CREADA", "actor": landlord, "at": ts("2026-06-30", 0),
         "data": {"property_id": prop, "kind": "SALIDA", "based_on": entry, "template_key": "piso_estandar", "rooms": x_rooms}}
    ]
    exit_changes = {
        (1, "Encimera"): ("DANADO", "Quemadura circular de unos 8 cm junto a la placa."),
        (3, "Paredes"): ("DANADO", "Cuatro agujeros de tacos y pintura desconchada."),
        (4, "Sofá"): ("DANADO", "Tapicería rasgada en el brazo izquierdo."),
        (4, "Suelo"): ("DESGASTE_NORMAL", "Rozaduras de uso en la zona de paso."),
        (2, "Grifos"): ("DESGASTE_NORMAL", "Cal en el grifo del lavabo."),
    }
    minute = 1
    for r in x_rooms:
        for e in r["elements"]:
            status, note = exit_changes.get((r["position"], e["name"]), ("BUENO", ""))
            x_events.append(
                {"type": "ELEMENTO_ACTUALIZADO", "actor": landlord, "at": ts("2026-06-30", minute),
                 "data": {"element_id": e["element_id"], "status": status, "note": note}}
            )
            minute += 1
    for label, rpos, name, seed, dmg in [("salida-encimera", 1, "Encimera", 0, True),
                                         ("salida-dormitorio-paredes", 3, "Paredes", 2, True),
                                         ("salida-sofa", 4, "Sofá", 3, True),
                                         ("salida-salon-suelo", 4, "Suelo", 4, False)]:
        x_events.append(photo_event(add_photo(label, seed, dmg), find_el(x_rooms, rpos, name), landlord, ts("2026-06-30", minute)))
        minute += 1
    x_events.append(
        {"type": "COMENTARIO_ANADIDO", "actor": tenant, "at": ts("2026-06-30", minute + 30),
         "data": {"comment_id": did("comment:suelo"), "element_id": find_el(x_rooms, 4, "Suelo"),
                  "text": "Estoy de acuerdo: el suelo solo tiene el desgaste normal de uso."}}
    )
    x_chain = fg.build_chain(exit_, x_events)

    def strip(chain: list[dict]) -> list[dict]:
        return [{k: ev[k] for k in ("seq", "type", "actor", "at", "data", "prev_hash", "hash")} for ev in chain]

    property_data = {
        "address": "Calle del Ave María 00, 3.º B, 28012 Madrid",
        "reference": "Piso compartido en Lavapiés",
        "contract_start": "2025-09-01",
        "deposit_cents": 85000,
    }
    # el PDF de la demo no lo genera este script: en la demo pdf_sha256 va vacío
    e_sealed = {"pdf_sha256": "", "sealed_at": e_chain[-1]["at"], "property": property_data}

    return {
        "format": 1,
        "notice": "Datos ficticios generados por shared/tools/gen_shared.py. No editar a mano.",
        "seal_key_demo": DEMO_SEAL_KEY,
        "users": [
            {"id": tenant, "email": "lucia@demo.fianzaguard.test", "display_name": "Lucía", "password": "Demo-Fianza-2026"},
            {"id": landlord, "email": "andres@demo.fianzaguard.test", "display_name": "Andrés", "password": "Demo-Fianza-2026"},
        ],
        "property": {
            "id": prop,
            **property_data,
            "created_by": landlord,
            "members": [{"user_id": landlord, "role": "CASERO"}, {"user_id": tenant, "role": "INQUILINO"}],
        },
        "photos": photos,
        "inspections": [
            {
                "id": entry, "kind": "ENTRADA", "based_on": None, "status": "CERRADA", "created_by": landlord,
                "signatures": [tenant_sig, landlord_sig], "events": strip(e_chain),
                "expected_state": e_state,
                "seal": {"root_hash": e_root, "root_mac_demo": fg.seal_mac(DEMO_SEAL_KEY, e_root, e_sealed),
                         "event_count": len(e_chain), "photo_count": e_photo_count,
                         "state_digest": e_events[-1]["data"]["state_digest"], "sealed_at": e_chain[-1]["at"]},
            },
            {
                "id": exit_, "kind": "SALIDA", "based_on": entry, "status": "BORRADOR", "created_by": landlord,
                "signatures": [], "events": strip(x_chain),
                "expected_state": project(x_events[0]["data"], x_events[1:]), "seal": None,
            },
        ],
    }


# ---------------------------------------------------------------- casos de verificación


def build_verify_vectors() -> dict:
    """Manipulaciones de una inspección sellada y los códigos VerifyProblem que deben dar back y front.

    Los códigos esperados van escritos a mano; cada implementación los comprueba en sus tests.
    """
    insp, actor, key = did("verify:inspection"), did("verify:actor"), "clave-de-prueba"
    photo, element = did("verify:photo"), did("verify:element")
    sha = fg.sha256_hex(b"foto")
    rooms = [{"room_id": did("verify:room"), "name": "Baño", "position": 1,
              "elements": [{"element_id": element, "name": "Grifos", "position": 1, "status": "BUENO",
                            "note": "", "photo_ids": [photo]}]}]
    prop, comment = did("verify:property"), did("verify:comment")
    nonce, name = "00112233445566778899aabbccddeeff", "Lucía Martín"
    commit = fg.name_commit(nonce, name)
    inputs = [
        {"type": "INSPECCION_CREADA", "actor": actor, "at": "2026-12-20T09:00:00.000Z",
         "data": {"property_id": prop, "kind": "ENTRADA"}},
        {"type": "FOTO_ANADIDA", "actor": actor, "at": "2026-12-20T09:01:00.000Z",
         "data": {"photo_id": photo, "element_id": element, "sha256_original": sha, "sha256_stored": sha,
                  "width": 4, "height": 3, "size_bytes": 4, "mime": "image/png"}},
        {"type": "COMENTARIO_ANADIDO", "actor": actor, "at": "2026-12-20T09:01:20.000Z",
         "data": {"comment_id": comment, "element_id": None, "text": "Todo correcto."}},
        {"type": "FIRMADA", "actor": actor, "at": "2026-12-20T09:01:40.000Z",
         "data": {"role": "INQUILINO", "name_commit": commit, "accepted": True, "drawn_sha256": None}},
        {"type": "CERRADA", "actor": actor, "at": "2026-12-20T09:02:00.000Z",
         "data": {"state_digest": fg.state_digest(insp, rooms), "photo_count": 1}},
    ]

    def strip(chain: list[dict]) -> list[dict]:
        return [{k: ev[k] for k in ("seq", "type", "actor", "at", "data", "prev_hash", "hash")} for ev in chain]

    chain = strip(fg.build_chain(insp, inputs))
    root = fg.root_hash(insp, len(chain), chain[-1]["hash"], [(photo, sha)])
    sealed = {"pdf_sha256": fg.sha256_hex(b"pdf"), "sealed_at": chain[-1]["at"],
              "property": {"address": "Calle Falsa 1", "reference": "Piso", "contract_start": "2026-09-01",
                           "deposit_cents": 85000}}
    records = {
        "property_id": prop,
        "kind": "ENTRADA",
        "photos": [{"photo_id": photo, "sha256_original": sha, "width": 4, "height": 3, "size_bytes": 4,
                    "mime": "image/png"}],
        "comments": [{"comment_id": comment, "element_id": None, "user_id": actor, "text": "Todo correcto.",
                      "created_at": "2026-12-20T09:01:20.000Z"}],
        "signatures": [{"role": "INQUILINO", "user_id": actor, "signed_at": "2026-12-20T09:01:40.000Z",
                        "name_commit": commit, "full_name": name, "nonce": nonce, "anonymized": False}],
    }
    base = {"inspection_id": insp, "chain": chain, "rooms": rooms, "photos": [[photo, sha]],
            "disk_sha": {photo: sha}, "seal_root": root, "seal_mac": fg.seal_mac(key, root, sealed),
            "sealed": sealed, "records": records,
            "seal_key": key, "qr_root": root}

    def with_event(index: int, **changes: object) -> list[dict]:
        return [{**ev, **changes} if i == index else ev for i, ev in enumerate(chain)]

    edited_rooms = [{**rooms[0], "name": "Aseo"}]
    backwards = [inputs[0], {**inputs[1], "at": "2026-12-20T08:00:00.000Z"}, *inputs[2:]]
    other = fg.sha256_hex(b"otra")

    def case(name: str, expected: list[list], **override: object) -> dict:
        return {"name": name, "override": override, "expected": expected}

    def with_record(key_: str, **changes: object) -> dict:
        return {**records, key_: [{**records[key_][0], **changes}]}

    table = [["STATE_DIGEST", None]]
    bad_seal = [["MAC_INVALID", None]]
    extra_comment = {**records["comments"][0], "comment_id": "inventado", "text": "Sin daños."}
    seal_changes = [
        ("pdf_sha256_editado", {"pdf_sha256": other}),
        ("fecha_de_sello_editada", {"sealed_at": "2025-01-01T00:00:00.000Z"}),
        *[(f"vivienda_{field}_editada", {"property": {**sealed["property"], field: value}})
          for field, value in (("address", "Otra calle 2"), ("reference", "Otro"),
                               ("contract_start", "2020-01-01"), ("deposit_cents", 1))],
    ]

    cases = [
        case("integra", []),
        case("comentario_insertado", table, records={**records, "comments": [*records["comments"], extra_comment]}),
        case("comentario_editado", table, records=with_record("comments", text="Otro texto.")),
        case("sha256_original_editado", table, records=with_record("photos", sha256_original=other)),
        case("nombre_del_firmante_editado", table, records=with_record("signatures", full_name="Otra Persona")),
        case("fecha_de_firma_editada", table,
             records=with_record("signatures", signed_at="2025-01-01T00:00:00.000Z")),
        case("firma_borrada", table, records={**records, "signatures": []}),
        case("nombre_borrado_sin_baja", table, records=with_record("signatures", full_name=None, nonce=None)),
        case("anonimizada", [], records=with_record("signatures", full_name=None, nonce=None, anonymized=True)),
        case("inspeccion_movida", table, records={**records, "property_id": "otra"}),
        *[case(label, bad_seal, sealed={**sealed, **changes}) for label, changes in seal_changes],
        case("dato_editado", [["EVENT_HASH", 2]], chain=with_event(1, data={**chain[1]["data"], "element_id": "x"})),
        case("marca_con_salto_final", [["EVENT_HASH", 2]], chain=with_event(1, at=chain[1]["at"] + "\n")),
        case("hueco_en_seq", [["SEQ_GAP", 4], ["CHAIN_BROKEN", 4], ["EVENT_HASH", 4], ["ROOT_MISMATCH", None],
                              ["QR_ROOT_MISMATCH", None]], chain=[*chain[:3], chain[4]], records={**records, "signatures": []}),
        case("orden_temporal", [["TIME_ORDER", 2], ["ROOT_MISMATCH", None], ["QR_ROOT_MISMATCH", None]],
             chain=strip(fg.build_chain(insp, backwards))),
        case("sin_cerrada", [["CHAIN_BROKEN", None], ["ROOT_MISMATCH", None], ["QR_ROOT_MISMATCH", None]],
             chain=chain[:-1]),
        case("estado_editado", [["STATE_DIGEST", 5]], rooms=edited_rooms),
        case("foto_alterada", [["PHOTO_HASH", None]], disk_sha={photo: other}),
        case("foto_ausente", [["PHOTO_MISSING", None]], disk_sha={photo: None}),
        case("foto_de_mas", [["PHOTO_COUNT", 5], ["ROOT_MISMATCH", None], ["QR_ROOT_MISMATCH", None]],
             photos=[[photo, sha], ["z", other]], disk_sha={photo: sha, "z": other}),
        case("clave_erronea", [["MAC_INVALID", None]], seal_key="otra"),
        case("raiz_del_sello_invalida", [["ROOT_MISMATCH", None], ["MAC_INVALID", None]], seal_root="no-hex"),
        case("qr_distinto", [["QR_ROOT_MISMATCH", None]], qr_root=other),
    ]
    return {"base": base, "cases": cases}


# ---------------------------------------------------------------- vectores


def build_vectors(demo: dict) -> dict:
    canonical_cases = [
        ("vacio", {}),
        ("orden_claves", {"b": 1, "a": 2, "a_b": 3, "a0": 4}),
        ("anidado", {"z": {"y": [3, 2, 1], "x": None}, "a": [{"d": True, "c": False}]}),
        ("enteros", {"cero": 0, "negativo": -42, "max_seguro": 9007199254740991, "min_seguro": -9007199254740991}),
        ("unicode_es", {"name": "Baño", "note": "Señal en el salón; pequeña raya en la puerta."}),
        ("emoji_y_cjk", {"note": "Todo bien 👍 — 部屋"}),
        ("escapes", {"note": "Comillas \" barra \\ y\nsalto de línea / barra normal"}),
        ("separadores_unicode", {"note": "a\u2028b\u2029c"}),
        ("lista_vacia_y_null", {"photo_ids": [], "drawn_sha256": None}),
    ]
    canonical_out = []
    for name, value in canonical_cases:
        c = fg.canonical(value)
        canonical_out.append({"name": name, "input": value, "canonical": c, "sha256": fg.sha256_hex(c.encode("utf-8"))})

    normalize_out = [
        {"name": "nfd_a_nfc", "input": "Ban\u0303o", "output": fg.normalize_text("Ban\u0303o")},
        {"name": "ya_nfc", "input": "Baño", "output": "Baño"},
        {"name": "salto_linea_permitido", "input": "línea 1\nlínea 2", "output": "línea 1\nlínea 2"},
    ]

    invalid = [
        {"name": "float", "input_json": '{"a":1.5}'},
        {"name": "entero_no_seguro", "input_json": '{"a":9007199254740992}'},
        {"name": "clave_mayuscula", "input_json": '{"A":1}'},
        {"name": "clave_no_ascii", "input_json": '{"año":1}'},
        {"name": "clave_empieza_por_digito", "input_json": '{"1a":1}'},
        {"name": "control_u0001", "input_json": '{"a":"x\\u0001y"}'},
        {"name": "tabulador", "input_json": '{"a":"x\\ty"}'},
        {"name": "del_u007f", "input_json": '{"a":"x\\u007fy"}'},
        {"name": "surrogate_suelto", "input_json": '{"a":"x\\ud800y"}'},
        {"name": "cadena_nfd_sin_normalizar", "input_json": '{"a":"Ban\\u0303o"}'},
        {"name": "clave_con_salto_final", "input_json": '{"a\\n":1}'},
    ]
    for case in invalid:
        try:
            fg.canonical(json.loads(case["input_json"]))
        except fg.CanonicalError:
            continue
        raise SystemExit(f"el caso inválido {case['name']} no se rechaza")

    invalid_timestamp = [
        "2026-12-20T09:00:00.000Z\n",
        "\n2026-12-20T09:00:00.000Z",
        "2026-12-20T09:00:00Z",
        "\u0662\u0660\u0662\u0666-12-20T09:00:00.000Z",
    ]
    invalid_prev_hash = ["0" * 64 + "\n", "A" * 64, "0" * 63]
    invalid_nonce = ["00" * 16 + "\n", "00 " * 16, "00" * 15, "zz" * 16]
    checks = [(invalid_timestamp, lambda v: fg.event_body("i", 1, "CERRADA", "a", v, {})),
              (invalid_prev_hash, lambda v: fg.event_hash(v, {})),
              (invalid_nonce, lambda v: fg.name_commit(v, "x"))]
    for values, check in checks:
        for value in values:
            try:
                check(value)
            except fg.CanonicalError:
                continue
            raise SystemExit(f"el valor inválido {value!r} no se rechaza")

    insp = "6f9a3c2e-8d41-4b7a-9e15-2c7d0b4a1f88"
    actor = "1d2c3b4a-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
    chain_input = [
        {"type": "INSPECCION_CREADA", "actor": actor, "at": "2026-12-20T09:00:00.000Z",
         "data": {"property_id": "9b8a7c6d-5e4f-4a3b-9c2d-1e0f9a8b7c6d", "kind": "ENTRADA", "based_on": None,
                  "template_key": "estudio",
                  "rooms": [{"room_id": "a0000000-0000-4000-8000-000000000001", "template_key": "bano", "name": "Baño",
                             "position": 1,
                             "elements": [{"element_id": "e0000000-0000-4000-8000-000000000001", "name": "Grifos", "position": 1}]}]}},
        {"type": "ELEMENTO_ACTUALIZADO", "actor": actor, "at": "2026-12-20T09:01:30.250Z",
         "data": {"element_id": "e0000000-0000-4000-8000-000000000001", "status": "DESGASTE_NORMAL", "note": "Cal en el grifo; \"leve\"."}},
        {"type": "FOTO_ANADIDA", "actor": actor, "at": "2026-12-20T09:02:00.000Z",
         "data": {"photo_id": "f0000000-0000-4000-8000-000000000001", "element_id": "e0000000-0000-4000-8000-000000000001",
                  "sha256_original": fg.sha256_hex(b"original"), "sha256_stored": fg.sha256_hex(b"stored"),
                  "width": 4032, "height": 3024, "size_bytes": 5242880, "mime": "image/jpeg"}},
        {"type": "FIRMADA", "actor": actor, "at": "2026-12-20T09:05:00.000Z",
         "data": {"role": "INQUILINO", "name_commit": fg.name_commit("00112233445566778899aabbccddeeff", "Lucía Martín"),
                  "accepted": True, "drawn_sha256": None}},
    ]
    chain = fg.build_chain(insp, chain_input)
    assert fg.verify_chain(insp, chain)
    state_rooms = [
        {"room_id": "a0000000-0000-4000-8000-000000000002", "name": "Salón", "position": 2,
         "elements": [{"element_id": "e0000000-0000-4000-8000-000000000003", "name": "Sofá", "position": 1,
                       "status": "DANADO", "note": "Rasgado", "photo_ids": ["f2", "f1"]}]},
        {"room_id": "a0000000-0000-4000-8000-000000000001", "name": "Baño", "position": 1,
         "elements": [{"element_id": "e0000000-0000-4000-8000-000000000002", "name": "Espejo", "position": 2,
                       "status": None, "note": "", "photo_ids": []},
                      {"element_id": "e0000000-0000-4000-8000-000000000001", "name": "Grifos", "position": 1,
                       "status": "BUENO", "note": "", "photo_ids": []}]},
    ]
    root_photos = [["f0000000-0000-4000-8000-000000000002", fg.sha256_hex(b"b")],
                   ["f0000000-0000-4000-8000-000000000001", fg.sha256_hex(b"a")]]
    root = fg.root_hash(insp, len(chain), chain[-1]["hash"], [tuple(p) for p in root_photos])
    mac_input = {"pdf_sha256": fg.sha256_hex(b"pdf"), "sealed_at": "2026-12-20T09:06:00.000Z",
                 "property": {"address": "Calle del Ave María 00", "reference": "Piso de Lavapiés",
                              "contract_start": "2025-09-01", "deposit_cents": 85000}}
    photo_samples = [b"", b"FianzaGuard", bytes(range(256))]

    return {
        "format": 1,
        "generated_by": "shared/tools/gen_shared.py (implementación de referencia: shared/tools/fg_reference.py)",
        "spec": "docs/architecture/hashing.md",
        "canonical": canonical_out,
        "normalize": normalize_out,
        "invalid": invalid,
        "invalid_timestamp": invalid_timestamp,
        "invalid_prev_hash": invalid_prev_hash,
        "invalid_nonce": invalid_nonce,
        "verify": build_verify_vectors(),
        "genesis": [{"inspection_id": i, "hash": fg.genesis_hash(i)} for i in (insp, demo["inspections"][0]["id"])],
        "chain": {
            "inspection_id": insp,
            "input": chain_input,
            "expected": [{"seq": ev["seq"], "canonical": ev["canonical"], "prev_hash": ev["prev_hash"], "hash": ev["hash"]} for ev in chain],
        },
        "state_digest": {"inspection_id": insp, "rooms": state_rooms, "expected": fg.state_digest(insp, state_rooms)},
        "root": {"inspection_id": insp, "event_count": len(chain), "last_event_hash": chain[-1]["hash"],
                 "photos": root_photos, "expected": root},
        "seal_mac": {"key": "clave-de-prueba", "root": root, "sealed": mac_input,
                     "expected": fg.seal_mac("clave-de-prueba", root, mac_input)},
        "name_commit": [
            {"nonce": "00112233445566778899aabbccddeeff", "name": "Lucía Martín", "expected": fg.name_commit("00112233445566778899aabbccddeeff", "Lucía Martín")},
            {"nonce": "00112233445566778899aabbccddeeff", "name": "Luci\u0301a Marti\u0301n", "expected": fg.name_commit("00112233445566778899aabbccddeeff", "Luci\u0301a Marti\u0301n")},
        ],
        "photo_sha256": [{"base64": base64.b64encode(b).decode("ascii"), "sha256": fg.sha256_hex(b)} for b in photo_samples],
        "demo_roots": [{"inspection_id": i["id"], "root_hash": i["seal"]["root_hash"]} for i in demo["inspections"] if i["seal"]],
    }


def main() -> None:
    demo = build_demo()
    vectors = build_vectors(demo)
    for ins in demo["inspections"]:
        assert fg.verify_chain(ins["id"], ins["events"])
    for name, obj in (("demo-data.json", demo), ("hash-vectors.json", vectors)):
        (SHARED / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"OK: {len(demo['photos'])} fotos, {sum(len(i['events']) for i in demo['inspections'])} eventos demo, "
          f"raíz entrada {demo['inspections'][0]['seal']['root_hash'][:16]}…")


if __name__ == "__main__":
    main()
