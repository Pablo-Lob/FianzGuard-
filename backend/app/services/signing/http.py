"""Cliente HTTP del motor de firma externo. Rutas y cabeceras salen de la configuración."""

from __future__ import annotations

import base64
import re
from urllib.parse import quote

import httpx

from app.config import Settings
from app.services.signing.base import RemoteRequest, RemoteState, Signer, SigningError

PDF_MAGIC = b"%PDF-"
TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]{6,120}")
STATE_BY_STATUS: dict[str, RemoteState] = {
    "signed": "SIGNED",
    "completed": "SIGNED",
    "rejected": "REJECTED",
    "revoked": "REJECTED",
    "expired": "EXPIRED",
}


class HttpSigningProvider:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self._settings = settings
        self._client = httpx.Client(
            base_url=settings.swh_base_url,
            timeout=settings.swh_timeout_seconds,
            follow_redirects=False,
            transport=transport,
        )

    @staticmethod
    def _check_token(token: str) -> None:
        if TOKEN_RE.fullmatch(token) is None:
            raise SigningError("identificador del motor de firma no válido", retryable=False)

    def close(self) -> None:
        self._client.close()

    def _headers(self) -> dict[str, str]:
        key = self._settings.swh_api_key.get_secret_value()
        scheme = self._settings.swh_auth_scheme
        return {self._settings.swh_auth_header: f"{scheme} {key}".strip()}

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = self._client.request(method, path, headers=self._headers(), **kwargs)
        except httpx.HTTPError as exc:
            # el mensaje de httpx puede incluir la URL; solo se conserva el tipo de fallo
            raise SigningError(f"sin respuesta del motor de firma ({type(exc).__name__})", retryable=True) from exc
        if response.status_code >= 400:
            retryable = response.status_code in (408, 425, 429) or response.status_code >= 500
            raise SigningError(f"el motor de firma respondió {response.status_code}", retryable=retryable)
        return response

    @staticmethod
    def _json(response: httpx.Response) -> dict:
        try:
            body = response.json()
        except ValueError as exc:
            raise SigningError("respuesta del motor de firma no válida", retryable=False) from exc
        if not isinstance(body, dict):
            raise SigningError("respuesta del motor de firma no válida", retryable=False)
        return body

    @staticmethod
    def _state(contract: dict) -> RemoteState:
        status = str(contract.get("status", "")).lower()
        if status in STATE_BY_STATUS:
            return STATE_BY_STATUS[status]
        return "PENDING"  # un estado desconocido nunca se da por firmado

    def create(self, reference: str, title: str, pdf: bytes, signers: list[Signer]) -> RemoteRequest:
        payload = {
            "title": f"{title} [{reference}]",
            "content": base64.b64encode(pdf).decode("ascii"),
            "content_format": "pdf",
            "signers": [{"name": s.name, "email": s.email} for s in signers],
            "signing_order": "sequential",
            "verification_channel": "email",
        }
        body = self._json(self._request("POST", self._settings.swh_create_path, json=payload))
        token = body.get("token")
        if not isinstance(token, str) or TOKEN_RE.fullmatch(token) is None:
            raise SigningError("el motor de firma no devolvió un identificador válido", retryable=False)
        return RemoteRequest(token, "PENDING")

    def find(self, reference: str) -> RemoteRequest | None:
        body = self._json(self._request("GET", self._settings.swh_list_path))
        contracts = body.get("contracts") or body.get("data") or []
        for contract in contracts:
            if not isinstance(contract, dict) or TOKEN_RE.fullmatch(str(contract.get("token", ""))) is None:
                continue
            if f"[{reference}]" in str(contract.get("title", "")):
                return RemoteRequest(str(contract["token"]), self._state(contract))
        return None

    def get(self, token: str) -> RemoteRequest:
        self._check_token(token)
        path = self._settings.swh_status_path.format(token=quote(token, safe=""))
        body = self._json(self._request("GET", path))
        contract = body.get("contract")
        if not isinstance(contract, dict):
            raise SigningError("respuesta del motor de firma no válida", retryable=False)
        return RemoteRequest(token, self._state(contract))

    def download_signed(self, token: str) -> bytes:
        self._check_token(token)
        path = self._settings.swh_download_path.format(token=quote(token, safe=""))
        data = self._request("GET", path).content
        if not data.startswith(PDF_MAGIC):
            raise SigningError("el motor de firma no devolvió un PDF", retryable=False)
        return data
