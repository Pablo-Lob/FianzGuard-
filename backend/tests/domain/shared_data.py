from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

SHARED_DIR = Path(__file__).resolve().parents[3] / "shared"


def load_shared_json(name: str) -> dict:
    return json.loads((SHARED_DIR / name).read_text(encoding="utf-8"))


def load_reference() -> ModuleType:
    """Carga shared/tools/fg_reference.py por ruta, sin añadir shared/ al sys.path."""
    path = SHARED_DIR / "tools" / "fg_reference.py"
    spec = importlib.util.spec_from_file_location("fg_reference_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VECTORS = load_shared_json("hash-vectors.json")
DEMO = load_shared_json("demo-data.json")
