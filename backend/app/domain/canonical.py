"""Serialización canónica v1 (docs/architecture/hashing.md, §1)."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any

FORMAT_VERSION = 1
MAX_SAFE_INT = 2**53 - 1
KEY_RE = re.compile(r"[a-z][a-z0-9_]*")
HEX64_RE = re.compile(r"[0-9a-f]{64}")
TIMESTAMP_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z")


class CanonicalError(ValueError):
    """Valor que no se puede representar en el formato canónico v1."""


def normalize_text(value: str) -> str:
    """Aplica NFC y rechaza controles (salvo \\n), U+007F y surrogates sueltos."""
    if not isinstance(value, str):
        raise CanonicalError(f"se esperaba una cadena, no {type(value).__name__}")
    for ch in value:
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            raise CanonicalError(f"surrogate suelto U+{cp:04X}")
        if (cp < 0x20 and ch != "\n") or cp == 0x7F:
            raise CanonicalError(f"carácter de control U+{cp:04X}")
    return unicodedata.normalize("NFC", value)


def is_hex64(value: Any) -> bool:
    return isinstance(value, str) and HEX64_RE.fullmatch(value) is not None


def is_timestamp(value: Any) -> bool:
    return isinstance(value, str) and TIMESTAMP_RE.fullmatch(value) is not None


def _validate(value: Any, path: str) -> None:
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INT:
            raise CanonicalError(f"{path}: entero fuera del rango seguro")
        return
    if isinstance(value, float):
        raise CanonicalError(f"{path}: no se admiten floats")
    if isinstance(value, str):
        if normalize_text(value) != value:
            raise CanonicalError(f"{path}: cadena no normalizada en NFC")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or KEY_RE.fullmatch(key) is None:
                raise CanonicalError(f"{path}: clave no permitida {key!r}")
            _validate(item, f"{path}.{key}")
        return
    raise CanonicalError(f"{path}: tipo no permitido {type(value).__name__}")


def canonical(value: Any) -> str:
    """Devuelve el JSON canónico de `value` o lanza CanonicalError."""
    _validate(value, "$")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def canonical_bytes(value: Any) -> bytes:
    return canonical(value).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
