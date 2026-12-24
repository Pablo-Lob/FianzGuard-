"""Interfaz del motor de firma externo y sus tipos."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

RemoteState = Literal["PENDING", "SIGNED", "REJECTED", "EXPIRED"]


class SigningError(Exception):
    """Fallo del motor externo. `retryable` indica si tiene sentido volver a intentarlo tal cual."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True, slots=True)
class Signer:
    name: str
    email: str


@dataclass(frozen=True, slots=True)
class RemoteRequest:
    token: str
    state: RemoteState


class SigningProvider(Protocol):
    def create(self, reference: str, title: str, pdf: bytes, signers: list[Signer]) -> RemoteRequest:
        """Crea la solicitud; los firmantes firman en el orden de la lista. `reference` va en el título."""
        ...

    def find(self, reference: str) -> RemoteRequest | None:
        """Busca una solicitud ya creada con esa referencia (reconciliación antes de reintentar)."""
        ...

    def get(self, token: str) -> RemoteRequest: ...

    def download_signed(self, token: str) -> bytes: ...
