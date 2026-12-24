"""Envío a firma con el motor externo, estado y aviso entrante (404 si la integración está apagada)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app import schemas
from app.deps import Context, Ctx, CurrentUser
from app.errors import ApiError, not_found
from app.models import SignatureRequest
from app.security import check_url, sign_url
from app.services import external_signing as service
from app.services import inspections as inspections_service
from app.services.signing import SigningProvider

logger = logging.getLogger(__name__)

router = APIRouter()
WEBHOOK_MAX_BYTES = 64 * 1024


def _provider(request: Request) -> SigningProvider:
    provider = getattr(request.app.state, "signing_provider", None)
    if provider is None:
        raise not_found()
    return provider


def _out(ctx: Ctx, signature_request: SignatureRequest) -> schemas.SignatureRequestOut:
    url = None
    if signature_request.signed_pdf_key:
        path = f"/api/files/signed-reports/{signature_request.inspection_id}.pdf"
        url = sign_url(ctx.settings.url_signing_key, path)
    return schemas.SignatureRequestOut(
        status=signature_request.status,
        consent_version=signature_request.consent_version,
        consent_at=signature_request.consent_at,
        attempts=signature_request.attempts,
        last_error=signature_request.last_error,
        signed_at=signature_request.signed_at,
        signed_pdf_sha256=signature_request.signed_pdf_sha256,
        signed_pdf_url=url,
    )


@router.post("/inspections/{inspection_id}/external-signature", status_code=202)
def send_to_signature(
    inspection_id: str, body: schemas.SignatureRequestIn, ctx: Context, user: CurrentUser, request: Request
) -> schemas.SignatureRequestOut:
    provider = _provider(request)
    inspection, _ = inspections_service.access(ctx.db, inspection_id, user.id)
    result = service.request_signature(ctx, provider, inspection, user, body.consent_version, body.others_informed)
    return _out(ctx, result)


@router.get("/inspections/{inspection_id}/external-signature")
def signature_status(
    inspection_id: str, ctx: Context, user: CurrentUser, request: Request
) -> schemas.SignatureRequestOut:
    provider = _provider(request)
    inspections_service.access(ctx.db, inspection_id, user.id)
    found = ctx.db.scalars(select(SignatureRequest).where(SignatureRequest.inspection_id == inspection_id)).first()
    if found is None:
        raise not_found()
    if found.status == "PENDIENTE_FIRMA":
        try:
            found = service.refresh(ctx, provider, found.id)
        except ApiError as error:
            if error.code != "SIGNING_UNAVAILABLE":
                raise
            ctx.db.refresh(found)  # el fallo ya se registró; se devuelve el último estado conocido
    return _out(ctx, found)


def _valid_signature(secret: str, body: bytes, header: str) -> bool:
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    received = header.removeprefix("sha256=").strip().lower()
    return received.isascii() and hmac.compare_digest(expected, received)


@router.post("/webhooks/signing")
async def signing_webhook(request: Request, ctx: Context) -> Response:
    provider = _provider(request)
    settings = ctx.settings
    body = await request.body()
    header = request.headers.get(settings.swh_webhook_signature_header, "")
    secret = settings.swh_webhook_secret.get_secret_value()
    if len(body) > WEBHOOK_MAX_BYTES or not header or not _valid_signature(secret, body, header):
        logger.warning("Aviso del motor de firma rechazado: firma ausente o no válida")
        raise ApiError(401, "UNAUTHORIZED", "Firma no válida.")
    try:
        token = json.loads(body).get("token")
    except (ValueError, AttributeError):
        token = None
    if not isinstance(token, str) or not token:
        raise ApiError(400, "BAD_REQUEST", "Petición no válida.")
    found = await run_in_threadpool(
        lambda: ctx.db.scalars(select(SignatureRequest).where(SignatureRequest.external_token == token)).first()
    )
    if found is None:
        logger.info("Aviso del motor de firma para una solicitud desconocida")
        return Response(status_code=204)
    # el aviso solo dispara la consulta: el estado se toma del motor, así un aviso repetido no cambia nada
    await run_in_threadpool(service.refresh, ctx, provider, found.id)  # bloquea (BD y red): fuera del bucle
    return Response(status_code=204)


@router.get("/files/signed-reports/{inspection_id}.pdf", response_class=Response)
def signed_report_file(inspection_id: str, ctx: Context, exp: str = "", sig: str = "") -> Response:
    check_url(ctx.settings.url_signing_key, f"/api/files/signed-reports/{inspection_id}.pdf", exp, sig)
    found = ctx.db.scalars(select(SignatureRequest).where(SignatureRequest.inspection_id == inspection_id)).first()
    data = ctx.storage.get(found.signed_pdf_key) if found and found.signed_pdf_key else None
    if data is None:
        raise not_found()
    headers = {
        "Cache-Control": "private, max-age=600",
        "Content-Disposition": f'inline; filename="fianzaguard-firmado-{inspection_id}.pdf"',
    }
    return Response(data, media_type="application/pdf", headers=headers)
