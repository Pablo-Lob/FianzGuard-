"""Modelo de datos (docs/architecture/data-model.md)."""

from __future__ import annotations

import uuid

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def new_id() -> str:
    return str(uuid.uuid4())


def _pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


def _fk(target: str) -> Mapped[str]:
    return mapped_column(ForeignKey(target), index=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = _pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[str] = mapped_column(String(24))
    anonymized_at: Mapped[str | None] = mapped_column(String(24))


class Property(Base):
    __tablename__ = "properties"
    __table_args__ = (CheckConstraint("deposit_cents >= 0"),)
    id: Mapped[str] = _pk()
    address: Mapped[str] = mapped_column(String(200))
    reference: Mapped[str] = mapped_column(String(80))
    contract_start: Mapped[str] = mapped_column(String(10))
    deposit_cents: Mapped[int] = mapped_column(BigInteger)
    created_by: Mapped[str] = _fk("users.id")
    created_at: Mapped[str] = mapped_column(String(24))


class PropertyMember(Base):
    __tablename__ = "property_members"
    __table_args__ = (UniqueConstraint("property_id", "role"),)
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(10))


class Inspection(Base):
    __tablename__ = "inspections"
    __table_args__ = (UniqueConstraint("property_id", "kind"),)
    id: Mapped[str] = _pk()
    property_id: Mapped[str] = _fk("properties.id")
    kind: Mapped[str] = mapped_column(String(7))
    status: Mapped[str] = mapped_column(String(20), default="BORRADOR")
    based_on_id: Mapped[str | None] = mapped_column(ForeignKey("inspections.id"))
    created_by: Mapped[str] = _fk("users.id")
    created_at: Mapped[str] = mapped_column(String(24))
    closed_at: Mapped[str | None] = mapped_column(String(24))
    version: Mapped[int] = mapped_column(default=1)


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("inspection_id", "position"),)
    id: Mapped[str] = _pk()
    inspection_id: Mapped[str] = _fk("inspections.id")
    template_key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    position: Mapped[int]


class Element(Base):
    __tablename__ = "elements"
    __table_args__ = (UniqueConstraint("room_id", "position"),)
    id: Mapped[str] = _pk()
    room_id: Mapped[str] = _fk("rooms.id")
    name: Mapped[str] = mapped_column(String(80))
    position: Mapped[int]
    status: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(String(1000), default="")
    updated_at: Mapped[str | None] = mapped_column(String(24))


class Photo(Base):
    __tablename__ = "photos"
    id: Mapped[str] = _pk()
    inspection_id: Mapped[str] = _fk("inspections.id")
    element_id: Mapped[str] = _fk("elements.id")
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    thumb_key: Mapped[str] = mapped_column(String(80), unique=True)
    mime: Mapped[str] = mapped_column(String(20))
    size_bytes: Mapped[int]
    width: Mapped[int]
    height: Mapped[int]
    sha256_original: Mapped[str] = mapped_column(String(64))
    sha256_stored: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[str] = mapped_column(String(24))
    uploaded_by: Mapped[str] = _fk("users.id")
    removed: Mapped[bool] = mapped_column(default=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (UniqueConstraint("inspection_id", "seq"),)
    id: Mapped[str] = _pk()
    inspection_id: Mapped[str] = _fk("inspections.id")
    seq: Mapped[int]
    type: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[str] = _fk("users.id")
    occurred_at: Mapped[str] = mapped_column(String(24))
    payload: Mapped[str] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class Signature(Base):
    __tablename__ = "signatures"
    __table_args__ = (UniqueConstraint("inspection_id", "role"),)
    id: Mapped[str] = _pk()
    inspection_id: Mapped[str] = _fk("inspections.id")
    user_id: Mapped[str] = _fk("users.id")
    role: Mapped[str] = mapped_column(String(10))
    signed_at: Mapped[str] = mapped_column(String(24))
    event_seq: Mapped[int]
    name_commit: Mapped[str] = mapped_column(String(64))
    drawn_key: Mapped[str | None] = mapped_column(String(80))


class SignerPii(Base):
    __tablename__ = "signer_pii"
    signature_id: Mapped[str] = mapped_column(ForeignKey("signatures.id", ondelete="CASCADE"), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    nonce: Mapped[str] = mapped_column(String(32))


class Comment(Base):
    __tablename__ = "comments"
    id: Mapped[str] = _pk()
    inspection_id: Mapped[str] = _fk("inspections.id")
    element_id: Mapped[str | None] = mapped_column(ForeignKey("elements.id"))
    user_id: Mapped[str] = _fk("users.id")
    text: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[str] = mapped_column(String(24))


class Invitation(Base):
    __tablename__ = "invitations"
    id: Mapped[str] = _pk()
    property_id: Mapped[str] = _fk("properties.id")
    role: Mapped[str] = mapped_column(String(10))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[str] = _fk("users.id")
    expires_at: Mapped[str] = mapped_column(String(24))
    used_at: Mapped[str | None] = mapped_column(String(24))
    used_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class Seal(Base):
    __tablename__ = "seals"
    inspection_id: Mapped[str] = mapped_column(ForeignKey("inspections.id"), primary_key=True)
    root_hash: Mapped[str] = mapped_column(String(64))
    root_mac: Mapped[str] = mapped_column(String(64))
    event_count: Mapped[int]
    photo_count: Mapped[int]
    state_digest: Mapped[str] = mapped_column(String(64))
    sealed_at: Mapped[str] = mapped_column(String(24))
    pdf_key: Mapped[str | None] = mapped_column(String(80))
    pdf_sha256: Mapped[str] = mapped_column(String(64))


class SignatureRequest(Base):
    """Firma con el motor externo de un informe ya sellado. No forma parte de la cadena ni del sello."""

    __tablename__ = "signature_requests"
    id: Mapped[str] = _pk()
    inspection_id: Mapped[str] = mapped_column(ForeignKey("inspections.id"), unique=True)
    requested_by: Mapped[str] = _fk("users.id")
    status: Mapped[str] = mapped_column(String(20))
    external_token: Mapped[str | None] = mapped_column(String(120))
    pdf_sha256_sent: Mapped[str] = mapped_column(String(64))
    consent_version: Mapped[str] = mapped_column(String(20))
    consent_at: Mapped[str] = mapped_column(String(24))
    others_informed: Mapped[bool]
    attempts: Mapped[int] = mapped_column(default=0)
    round: Mapped[int] = mapped_column(default=1)  # solicitud nueva en el motor tras un rechazo o una caducidad
    last_error: Mapped[str | None] = mapped_column(String(300))
    polled_at: Mapped[str | None] = mapped_column(String(24))
    signed_pdf_key: Mapped[str | None] = mapped_column(String(80))
    signed_pdf_sha256: Mapped[str | None] = mapped_column(String(64))
    signed_mac: Mapped[str | None] = mapped_column(String(64))
    signed_at: Mapped[str | None] = mapped_column(String(24))
    created_at: Mapped[str] = mapped_column(String(24))
    updated_at: Mapped[str] = mapped_column(String(24))


class SignatureConsent(Base):
    """Historial de consentimientos para enviar un informe a firma externa. Solo se inserta (triggers)."""

    __tablename__ = "signature_consents"
    id: Mapped[str] = _pk()
    signature_request_id: Mapped[str] = _fk("signature_requests.id")
    user_id: Mapped[str] = _fk("users.id")
    version: Mapped[str] = mapped_column(String(20))
    others_informed: Mapped[bool]
    accepted_at: Mapped[str] = mapped_column(String(24))
