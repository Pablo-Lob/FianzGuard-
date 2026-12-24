"""Firma del informe sellado con un motor de firma externo (opcional, apagada por defecto)."""

from __future__ import annotations

import logging

from sqlalchemy import select

from app.clock import now_ts
from app.db import begin_write
from app.deps import Ctx
from app.domain.canonical import sha256_hex
from app.domain.seal import signed_mac
from app.errors import ApiError, invalid_state
from app.models import Inspection, PropertyMember, Seal, SignatureRequest, User, new_id
from app.services.signing import Signer, SigningError, SigningProvider
from app.storage import new_key

logger = logging.getLogger(__name__)

ROLE_ORDER = ("INQUILINO", "CASERO")
RESENDABLE = ("ENVIANDO", "FALLIDA", "RECHAZADA", "EXPIRADA")
FINAL_REMOTE = {"REJECTED": "RECHAZADA", "EXPIRED": "EXPIRADA"}
MAX_ERROR_CHARS = 300


def reference_of(request: SignatureRequest) -> str:
    return f"FG-{request.id}-{request.round}"


def unavailable() -> ApiError:
    return ApiError(502, "SIGNING_UNAVAILABLE", "El servicio de firma no está disponible. Inténtalo de nuevo.")


def signers_of(ctx: Ctx, inspection: Inspection) -> list[Signer]:
    """Inquilino primero y propietario después; solo los dos miembros de la vivienda."""
    query = (
        select(PropertyMember.role, User.display_name, User.email)
        .join(User, User.id == PropertyMember.user_id)
        .where(PropertyMember.property_id == inspection.property_id)
    )
    by_role = {role: Signer(name, email) for role, name, email in ctx.db.execute(query)}
    if set(by_role) != set(ROLE_ORDER):
        raise invalid_state("Hacen falta el inquilino y el propietario para firmar.")
    return [by_role[role] for role in ROLE_ORDER]


def _sealed_pdf(ctx: Ctx, seal: Seal) -> bytes:
    data = ctx.storage.get(seal.pdf_key) if seal.pdf_key else None
    if data is None or sha256_hex(data) != seal.pdf_sha256:
        raise invalid_state("No se puede enviar a firma: el PDF sellado no está disponible o ha cambiado.")
    if len(data) > ctx.settings.swh_max_pdf_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", "El informe supera el tamaño máximo que admite el servicio de firma.")
    return data


def _fail(ctx: Ctx, request: SignatureRequest, error: SigningError) -> ApiError:
    request.status = "FALLIDA"
    request.last_error = str(error)[:MAX_ERROR_CHARS]
    request.updated_at = now_ts()
    ctx.db.commit()
    logger.warning(
        "Fallo del motor de firma en %s (reintentable=%s): %s", reference_of(request), error.retryable, error
    )
    return unavailable()


def request_signature(
    ctx: Ctx, provider: SigningProvider, inspection: Inspection, user: User, consent_version: str, others_informed: bool
) -> SignatureRequest:
    settings = ctx.settings
    if consent_version != settings.swh_consent_version or others_informed is not True:
        raise ApiError(
            422,
            "CONSENT_REQUIRED",
            "Hace falta aceptar la versión vigente del consentimiento y avisar a los demás firmantes.",
        )
    begin_write(ctx.db)
    inspection = ctx.db.get(Inspection, inspection.id, with_for_update=True)
    seal = ctx.db.get(Seal, inspection.id)
    if inspection.status != "CERRADA" or seal is None:
        raise invalid_state("Solo se puede enviar a firma un informe sellado.")
    pdf = _sealed_pdf(ctx, seal)
    signers = signers_of(ctx, inspection)
    request = ctx.db.scalars(select(SignatureRequest).where(SignatureRequest.inspection_id == inspection.id)).first()
    if request is not None and request.status not in RESENDABLE:
        raise invalid_state("Este informe ya está enviado a firma.")
    moment = now_ts()
    if request is None:
        request = SignatureRequest(
            id=new_id(),
            inspection_id=inspection.id,
            requested_by=user.id,
            status="ENVIANDO",
            pdf_sha256_sent=sha256_hex(pdf),
            consent_version=consent_version,
            consent_at=moment,
            others_informed=True,
            round=1,
            created_at=moment,
            updated_at=moment,
        )
        ctx.db.add(request)
    if request.status in ("RECHAZADA", "EXPIRADA"):
        request.round += 1  # la solicitud anterior sigue cerrada en el motor: esta es otra
    request.requested_by = user.id
    request.status = "ENVIANDO"
    request.external_token = None
    request.pdf_sha256_sent = sha256_hex(pdf)
    request.consent_version = consent_version
    request.consent_at = moment
    request.others_informed = True
    request.attempts = (request.attempts or 0) + 1
    request.last_error = None
    request.updated_at = moment
    ctx.db.commit()  # ENVIANDO queda guardado antes de llamar fuera: si se pierde la respuesta, se reconcilia
    try:
        remote = provider.find(reference_of(request)) or provider.create(
            reference_of(request), f"Informe FianzaGuard {inspection.id}", pdf, signers
        )
    except SigningError as error:
        raise _fail(ctx, request, error) from error
    request.status = "PENDIENTE_FIRMA"
    request.external_token = remote.token
    request.updated_at = now_ts()
    ctx.db.commit()
    return request


def refresh(ctx: Ctx, provider: SigningProvider, request_id: str) -> SignatureRequest:
    """Consulta al motor y, si todos han firmado, guarda el PDF firmado. Idempotente (sondeo y webhook).

    La consulta al motor se hace sin transacción abierta; el resultado se aplica después bajo bloqueo.
    """
    request = ctx.db.get(SignatureRequest, request_id)
    if request is None or request.status != "PENDIENTE_FIRMA" or not request.external_token:
        return request
    token = request.external_token
    ctx.db.commit()  # cierra la lectura: no se mantiene ninguna transacción durante las llamadas de red
    remote_state, signed, error = "PENDING", None, None
    try:
        remote_state = provider.get(token).state
        if remote_state == "SIGNED":
            signed = provider.download_signed(token)
    except SigningError as exc:
        error = exc
    begin_write(ctx.db)
    request = ctx.db.get(SignatureRequest, request_id, with_for_update=True)
    if request.status != "PENDIENTE_FIRMA" or request.external_token != token:
        ctx.db.commit()  # otra petición ya lo resolvió
        return request
    if error is not None:
        if error.retryable:
            ctx.db.commit()
            logger.warning("No se pudo consultar %s: %s", reference_of(request), error)
            raise unavailable()
        raise _fail(ctx, request, error)
    if signed is not None:
        return _store_signed(ctx, request, signed)
    if remote_state in FINAL_REMOTE:
        request.status = FINAL_REMOTE[remote_state]
        request.updated_at = now_ts()
    ctx.db.commit()
    return request


def _store_signed(ctx: Ctx, request: SignatureRequest, signed: bytes) -> SignatureRequest:
    seal = ctx.db.get(Seal, request.inspection_id)
    key = new_key("signed", "pdf")
    try:
        ctx.storage.put(key, signed)
        digest = sha256_hex(signed)
        request.signed_pdf_key = key
        request.signed_pdf_sha256 = digest
        request.signed_mac = signed_mac(
            ctx.settings.seal_key, seal.root_hash, seal.pdf_sha256, digest, request.external_token
        )
        request.status = "FIRMADA"
        request.signed_at = request.updated_at = now_ts()
        ctx.db.commit()
    except BaseException:
        ctx.db.rollback()
        ctx.storage.delete(key)
        raise
    return request
