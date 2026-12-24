"""Cliente HTTP del motor de firma externo. Rutas y cabeceras salen de la configuración."""

from __future__ import annotations

import base64
import json
import re
import time
from urllib.parse import quote

import httpx

from app.config import Settings
from app.services.signing.base import RemoteRequest, RemoteState, Signer, SigningError

PDF_MAGIC = b"%PDF-"
MAX_JSON_BYTES = 1024 * 1024
PAGINATION_MARKERS = ("next", "next_page", "next_cursor", "has_more", "more")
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

    def _request(self, method: str, path: str, max_bytes: int, **kwargs) -> bytes:
        """Cuerpo de la respuesta con tope de tamaño y de tiempo total; sin compresión (no hay descompresión masiva)."""
        deadline = time.monotonic() + self._settings.swh_total_timeout_seconds
        headers = {**self._headers(), "Accept-Encoding": "identity"}
        try:
            with self._client.stream(method, path, headers=headers, **kwargs) as response:
                if response.status_code >= 400:
                    retryable = response.status_code in (408, 425, 429) or response.status_code >= 500
                    raise SigningError(f"el motor de firma respondió {response.status_code}", retryable=retryable)
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > max_bytes:
                        raise SigningError("respuesta del motor de firma demasiado grande", retryable=False)
                    if time.monotonic() > deadline:
                        raise SigningError("el motor de firma tardó demasiado en responder", retryable=True)
                return bytes(body)
        except httpx.HTTPError as exc:
            # el mensaje de httpx puede incluir la URL; solo se conserva el tipo de fallo
            raise SigningError(f"sin respuesta del motor de firma ({type(exc).__name__})", retryable=True) from exc

    @staticmethod
    def _json(raw: bytes) -> dict:
        try:
            body = json.loads(raw)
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
        body = self._json(self._request("POST", self._settings.swh_create_path, MAX_JSON_BYTES, json=payload))
        token = body.get("token")
        if not isinstance(token, str) or TOKEN_RE.fullmatch(token) is None:
            raise SigningError("el motor de firma no devolvió un identificador válido", retryable=False)
        return RemoteRequest(token, "PENDING")

    def find(self, reference: str) -> RemoteRequest | None:
        body = self._json(self._request("GET", self._settings.swh_list_path, MAX_JSON_BYTES))
        contracts = body.get("contracts") or body.get("data") or []
        if not isinstance(contracts, list):
            raise SigningError("respuesta del motor de firma no válida", retryable=False)
        for contract in contracts:
            if not isinstance(contract, dict) or TOKEN_RE.fullmatch(str(contract.get("token", ""))) is None:
                continue
            if f"[{reference}]" in str(contract.get("title", "")):
                return RemoteRequest(str(contract["token"]), self._state(contract))
        page, pages = body.get("page"), body.get("pages")
        more_pages = isinstance(page, int) and isinstance(pages, int) and page < pages
        if more_pages or any(body.get(marker) for marker in PAGINATION_MARKERS):
            # sin ver el resto de páginas no se puede asegurar que la solicitud no exista: no se crea otra
            raise SigningError("la lista del motor de firma está paginada", retryable=False)
        return None

    def get(self, token: str) -> RemoteRequest:
        self._check_token(token)
        path = self._settings.swh_status_path.format(token=quote(token, safe=""))
        body = self._json(self._request("GET", path, MAX_JSON_BYTES))
        contract = body.get("contract")
        if not isinstance(contract, dict):
            raise SigningError("respuesta del motor de firma no válida", retryable=False)
        return RemoteRequest(token, self._state(contract))

    def download_signed(self, token: str) -> bytes:
        self._check_token(token)
        path = self._settings.swh_download_path.format(token=quote(token, safe=""))
        data = self._request("GET", path, self._settings.swh_max_signed_pdf_mb * 1024 * 1024)
        if not data.startswith(PDF_MAGIC):
            raise SigningError("el motor de firma no devolvió un PDF", retryable=False)
        return data
