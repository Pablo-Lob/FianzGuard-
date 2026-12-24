"""Firma del informe sellado con un motor de firma externo (opcional, apagada por defecto)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select

from app.clock import now_ts
from app.db import begin_write
from app.deps import Ctx
from app.domain.canonical import sha256_hex
from app.domain.seal import signed_mac
from app.errors import ApiError, invalid_state
from app.models import Inspection, PropertyMember, Seal, SignatureConsent, SignatureRequest, User, new_id
from app.ratelimit import SlidingWindowLimiter, too_many_requests
from app.services.pdf import ROOT_MARKER
from app.services.signing import Signer, SigningError, SigningProvider
from app.storage import new_key

logger = logging.getLogger(__name__)

ROLE_ORDER = ("INQUILINO", "CASERO")
RESENDABLE = ("ENVIANDO", "FALLIDA", "RECHAZADA", "EXPIRADA")
FINAL_REMOTE = {"REJECTED": "RECHAZADA", "EXPIRED": "EXPIRADA"}
MAX_ERROR_CHARS = 300
TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def _age_seconds(timestamp: str) -> float:
    return (datetime.now(UTC) - datetime.strptime(timestamp, TS_FORMAT).replace(tzinfo=UTC)).total_seconds()


def reference_of(request_id: str, round_: int) -> str:
    return f"FG-{request_id}-{round_}"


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


def _locked(ctx: Ctx, request_id: str) -> SignatureRequest:
    begin_write(ctx.db)
    return ctx.db.get(SignatureRequest, request_id, with_for_update=True)


def _fail(ctx: Ctx, request_id: str, error: SigningError, *, expected: str, reference: str | None = None) -> ApiError:
    """Marca FALLIDA solo si la solicitud sigue como cuando empezó la llamada (si no, se canceló o ya avanzó)."""
    request = _locked(ctx, request_id)
    if request.status != expected or (reference and reference_of(request.id, request.round) != reference):
        ctx.db.commit()
        logger.warning("Fallo del motor de firma ignorado: la solicitud %s ya no está en %s", request_id, expected)
        return unavailable()
    request.status = "FALLIDA"
    request.last_error = str(error)[:MAX_ERROR_CHARS]
    request.updated_at = now_ts()
    reference = reference_of(request.id, request.round)
    ctx.db.commit()
    logger.warning("Fallo del motor de firma en %s (reintentable=%s): %s", reference, error.retryable, error)
    return unavailable()


def _prepare_send(
    ctx: Ctx, inspection_id: str, user_id: str, consent_version: str
) -> tuple[SignatureRequest, bytes, list[Signer]]:
    """Valida y deja la solicitud en ENVIANDO (con su consentimiento) bajo bloqueo; después se suelta el ORM."""
    settings = ctx.settings
    begin_write(ctx.db)
    inspection = ctx.db.get(Inspection, inspection_id, with_for_update=True)
    seal = ctx.db.get(Seal, inspection_id)
    if inspection.status != "CERRADA" or seal is None:
        raise invalid_state("Solo se puede enviar a firma un informe sellado.")
    pdf = _sealed_pdf(ctx, seal)
    signers = signers_of(ctx, inspection)
    request = ctx.db.scalars(select(SignatureRequest).where(SignatureRequest.inspection_id == inspection_id)).first()
    moment = now_ts()
    if request is not None:
        if request.status not in RESENDABLE:
            raise invalid_state("Este informe ya está enviado a firma.")
        if request.status == "ENVIANDO" and _age_seconds(request.updated_at) < settings.swh_sending_stale_minutes * 60:
            raise invalid_state("Ya hay un envío en curso para este informe. Espera unos minutos.")
        if request.attempts >= settings.swh_max_attempts:
            raise invalid_state("Se ha alcanzado el máximo de envíos a firma de este informe.")
    else:
        request = SignatureRequest(
            id=new_id(),
            inspection_id=inspection_id,
            requested_by=user_id,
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
    request.requested_by = user_id
    request.status = "ENVIANDO"
    request.external_token = None
    request.pdf_sha256_sent = sha256_hex(pdf)
    request.consent_version = consent_version
    request.consent_at = moment
    request.others_informed = True
    request.attempts = (request.attempts or 0) + 1
    request.last_error = None
    request.updated_at = moment
    ctx.db.flush()
    ctx.db.add(
        SignatureConsent(
            signature_request_id=request.id,
            user_id=user_id,
            version=consent_version,
            others_informed=True,
            accepted_at=moment,
        )
    )
    ctx.db.commit()  # ENVIANDO queda guardado antes de llamar fuera: si se pierde la respuesta, se reconcilia
    return request, pdf, signers


def request_signature(
    ctx: Ctx,
    provider: SigningProvider,
    limiter: SlidingWindowLimiter,
    inspection_id: str,
    user_id: str,
    consent_version: str,
    others_informed: bool,
) -> SignatureRequest:
    if consent_version != ctx.settings.swh_consent_version or others_informed is not True:
        raise ApiError(
            422,
            "CONSENT_REQUIRED",
            "Hace falta aceptar la versión vigente del consentimiento y avisar a los demás firmantes.",
        )
    wait = limiter.retry_after(user_id)
    if wait:
        raise too_many_requests(wait)
    request, pdf, signers = _prepare_send(ctx, inspection_id, user_id, consent_version)
    limiter.record(user_id)
    # desde aquí solo valores simples: la sesión no se usa mientras dura la llamada de red
    request_id, reference = request.id, reference_of(request.id, request.round)
    title = f"Informe FianzaGuard {inspection_id}"
    logger.info(
        "Envío a firma externa: inspección=%s usuario=%s solicitud=%s consentimiento=v%s firmantes=%d",
        inspection_id,
        user_id,
        request_id,
        consent_version,
        len(signers),
    )
    try:
        remote = provider.find(reference) or provider.create(reference, title, pdf, signers)
    except SigningError as error:
        raise _fail(ctx, request_id, error, expected="ENVIANDO", reference=reference) from error
    request = _locked(ctx, request_id)
    if request.status == "ENVIANDO" and reference_of(request.id, request.round) == reference:
        request.status = "PENDIENTE_FIRMA"
        request.external_token = remote.token
        request.updated_at = now_ts()
    ctx.db.commit()
    return request


def refresh(ctx: Ctx, provider: SigningProvider, request_id: str, *, force: bool = False) -> SignatureRequest:
    """Consulta al motor y, si todos han firmado, guarda el PDF firmado. Idempotente (sondeo y webhook).

    La consulta al motor se hace sin transacción abierta; el resultado se aplica después bajo bloqueo.
    Sin `force` no se consulta si la última consulta tiene menos de `FG_SWH_MIN_POLL_SECONDS`.
    """
    request = ctx.db.get(SignatureRequest, request_id)
    if request is None or request.status != "PENDIENTE_FIRMA" or not request.external_token:
        return request
    if not force and request.polled_at and _age_seconds(request.polled_at) < ctx.settings.swh_min_poll_seconds:
        return request
    token = request.external_token
    request = _locked(ctx, request_id)
    request.polled_at = now_ts()
    ctx.db.commit()  # cierra la transacción: no se mantiene ninguna durante las llamadas de red
    remote_state, signed, error = "PENDING", None, None
    try:
        remote_state = provider.get(token).state
        if remote_state == "SIGNED":
            signed = provider.download_signed(token)
    except SigningError as exc:
        error = exc
    request = _locked(ctx, request_id)
    if request.status != "PENDIENTE_FIRMA" or request.external_token != token:
        ctx.db.commit()  # otra petición ya lo resolvió o se canceló
        return request
    if error is not None:
        if error.retryable:
            logger.warning("No se pudo consultar %s: %s", reference_of(request.id, request.round), error)
            ctx.db.commit()
            raise unavailable()
        raise _fail(ctx, request_id, error, expected="PENDIENTE_FIRMA")
    if signed is not None:
        return _store_signed(ctx, request, signed)
    if remote_state in FINAL_REMOTE:
        request.status = FINAL_REMOTE[remote_state]
        request.updated_at = now_ts()
    ctx.db.commit()
    return request


def _store_signed(ctx: Ctx, request: SignatureRequest, signed: bytes) -> SignatureRequest:
    seal = ctx.db.get(Seal, request.inspection_id)
    request_id = request.id
    members = (
        select(User.anonymized_at)
        .join(PropertyMember, PropertyMember.user_id == User.id)
        .join(Inspection, Inspection.property_id == PropertyMember.property_id)
        .where(Inspection.id == request.inspection_id)
    )
    anyone_left = any(at is not None for at in ctx.db.scalars(members))
    if anyone_left or seal.pdf_key is None:
        # una parte se dio de baja: el PDF firmado contiene sus nombres y no se guarda
        request.status, request.external_token, request.updated_at = "CANCELADA", None, now_ts()
        ctx.db.commit()
        return request
    if (ROOT_MARKER + seal.root_hash).encode("ascii") not in signed:
        ctx.db.rollback()
        error = SigningError("el PDF firmado no corresponde al informe sellado", retryable=False)
        raise _fail(ctx, request_id, error, expected="PENDIENTE_FIRMA")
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
