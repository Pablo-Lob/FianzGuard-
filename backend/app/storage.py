"""Almacenamiento de ficheros. `Storage` es la interfaz que implementaría un backend S3."""

from __future__ import annotations

import re
import secrets
from pathlib import Path
from typing import Protocol

KEY_RE = re.compile(r"[a-z]+/[0-9a-f]{32}\.[a-z]+")


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes | None: ...
    def delete(self, key: str) -> None: ...


def new_key(folder: str, extension: str) -> str:
    return f"{folder}/{secrets.token_hex(16)}.{extension}"


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        if KEY_RE.fullmatch(key) is None:
            raise ValueError(f"clave de almacenamiento no válida: {key!r}")
        return self.root / key

    def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes | None:
        path = self._path(key)
        return path.read_bytes() if path.is_file() else None

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)
