"""Doble en memoria del motor de firma: tests y modo demo sin red."""

from __future__ import annotations

from app.services.signing.base import RemoteRequest, RemoteState, Signer, SigningError

SIGNATURE_MARK = b"\n%% firmado (doble de pruebas)\n"


class FakeSigningProvider:
    def __init__(self) -> None:
        self.requests: dict[str, dict] = {}
        self.fail_next: list[SigningError] = []
        self.calls: list[str] = []
        self.lose_next_create_response = False
        self.signed_override: bytes | None = None

    def _maybe_fail(self, call: str) -> None:
        self.calls.append(call)
        if self.fail_next:
            raise self.fail_next.pop(0)

    def create(self, reference: str, title: str, pdf: bytes, signers: list[Signer]) -> RemoteRequest:
        self._maybe_fail("create")
        token = f"fake-{len(self.requests) + 1}"
        self.requests[token] = {
            "reference": reference,
            "title": title,
            "pdf": pdf,
            "signers": signers,
            "state": "PENDING",
        }
        if self.lose_next_create_response:  # la solicitud existe pero quien llama no llega a saberlo
            self.lose_next_create_response = False
            raise SigningError("respuesta perdida", retryable=True)
        return RemoteRequest(token, "PENDING")

    def find(self, reference: str) -> RemoteRequest | None:
        self._maybe_fail("find")
        for token, data in self.requests.items():
            if data["reference"] == reference:
                return RemoteRequest(token, data["state"])
        return None

    def get(self, token: str) -> RemoteRequest:
        self._maybe_fail("get")
        if token not in self.requests:
            raise SigningError("solicitud desconocida", retryable=False)
        return RemoteRequest(token, self.requests[token]["state"])

    def download_signed(self, token: str) -> bytes:
        self._maybe_fail("download")
        if self.signed_override is not None:
            return self.signed_override
        return self.requests[token]["pdf"] + SIGNATURE_MARK

    def set_state(self, token: str, state: RemoteState) -> None:
        self.requests[token]["state"] = state
