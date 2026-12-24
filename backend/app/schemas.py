"""DTO del contrato (docs/architecture/api.md)."""

from __future__ import annotations

import datetime
import re
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictInt

from app.domain.canonical import MAX_SAFE_INT, normalize_text

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

Role = Literal["INQUILINO", "CASERO"]
InspectionKind = Literal["ENTRADA", "SALIDA"]
InspectionStatus = Literal["BORRADOR", "FIRMADA_INQUILINO", "FIRMADA_AMBOS", "CERRADA"]
ElementStatus = Literal["BUENO", "DESGASTE_NORMAL", "DANADO", "FALTA"]


def _clean(value: str) -> str:
    return normalize_text(value.replace("\r\n", "\n")).strip()


def _limit(max_length: int) -> AfterValidator:
    """Longitud máxima tras normalizar: NFC puede alargar el texto (p. ej. U+0344 pasa a dos caracteres)."""

    def check(value: str) -> str:
        if len(value) > max_length:
            raise ValueError(f"no puede superar {max_length} caracteres")
        return value

    return AfterValidator(check)


def _required(value: str) -> str:
    if not value:
        raise ValueError("no puede estar vacío")
    return value


def _email(value: str) -> str:
    if EMAIL_RE.fullmatch(value) is None:
        raise ValueError("correo electrónico no válido")
    return value.lower()


def _iso_date(value: str) -> str:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError("la fecha debe ser YYYY-MM-DD")
    datetime.date.fromisoformat(value)
    return value


def _text(max_length: int):
    return Annotated[
        str, Field(max_length=max_length), AfterValidator(_clean), _limit(max_length), AfterValidator(_required)
    ]


Email = Annotated[str, Field(max_length=254), AfterValidator(_clean), _limit(254), AfterValidator(_email)]
Password = Annotated[str, Field(min_length=1, max_length=128)]
Note = Annotated[str, Field(max_length=1000), AfterValidator(_clean), _limit(1000)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterIn(In):
    email: Email
    password: Annotated[str, Field(min_length=10, max_length=128)]
    display_name: _text(60)


class LoginIn(In):
    email: Email
    password: Password


class DeleteAccountIn(In):
    password: Password


class PropertyIn(In):
    address: _text(200)
    reference: _text(80)
    contract_start: Annotated[str, AfterValidator(_iso_date)]
    deposit_cents: Annotated[StrictInt, Field(ge=0, le=MAX_SAFE_INT)]
    role: Role


class InspectionIn(In):
    kind: InspectionKind
    template_key: Annotated[str, Field(max_length=40)] | None = None


class ElementPatch(In):
    status: ElementStatus
    note: Note
    version: Annotated[StrictInt, Field(ge=1, le=MAX_SAFE_INT)]


class CommentIn(In):
    element_id: Annotated[str, Field(max_length=36)] | None
    text: _text(1000)


class SignIn(In):
    full_name: _text(120)
    accept: StrictBool
    version: Annotated[StrictInt, Field(ge=1)]
    drawn_png_base64: Annotated[str, Field(max_length=700_000)] | None = None


class HealthOut(BaseModel):
    status: Literal["ok"] = "ok"


class UserOut(BaseModel):
    id: str
    email: str
    display_name: str


class AuthOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut


class Member(BaseModel):
    user_id: str
    display_name: str
    role: Role


class Progress(BaseModel):
    done: int
    total: int


class InspectionSummary(BaseModel):
    id: str
    kind: InspectionKind
    status: InspectionStatus
    progress: Progress
    created_at: str
    closed_at: str | None


class PropertySummary(BaseModel):
    id: str
    reference: str
    address: str
    my_role: Role
    entry: InspectionSummary | None
    exit: InspectionSummary | None


class PropertyDetail(PropertySummary):
    contract_start: str
    deposit_cents: int
    members: list[Member]


class InvitationOut(BaseModel):
    token: str
    url: str
    role: Role
    expires_at: str


class InvitationPreview(BaseModel):
    property_reference: str
    inviter_name: str
    role: Role
    expires_at: str


class PhotoOut(BaseModel):
    id: str
    element_id: str
    url: str
    thumb_url: str
    sha256_original: str
    sha256_stored: str
    width: int
    height: int
    size_bytes: int
    mime: str
    created_at: str


class ElementOut(BaseModel):
    id: str
    name: str
    position: int
    status: ElementStatus | None
    note: str
    photos: list[PhotoOut]


class RoomOut(BaseModel):
    id: str
    name: str
    position: int
    template_key: str
    elements: list[ElementOut]


class SignatureOut(BaseModel):
    role: Role
    display_name: str
    signed_at: str


class CommentOut(BaseModel):
    id: str
    element_id: str | None
    author_role: Role
    text: str
    created_at: str


class SealOut(BaseModel):
    root_hash: str
    root_mac: str
    event_count: int
    photo_count: int
    sealed_at: str
    verify_url: str
    pdf_sha256: str


class InspectionDetail(BaseModel):
    id: str
    property_id: str
    kind: InspectionKind
    status: InspectionStatus
    based_on: str | None
    version: int
    progress: Progress
    rooms: list[RoomOut]
    signatures: list[SignatureOut]
    comments: list[CommentOut]
    seal: SealOut | None
    report_url: str
    my_role: Role
    next_signer: Role | None


class EventOut(BaseModel):
    seq: int
    type: str
    actor_role: Role | None
    at: str
    data: dict[str, Any]
    prev_hash: str
    hash: str


class ComparisonItem(BaseModel):
    room: str
    element: str
    entry_status: ElementStatus | None
    exit_status: ElementStatus | None
    change: Literal["EMPEORA", "IGUAL", "MEJORA", "SIN_DATOS"]
    imputable: bool
    entry_photos: list[PhotoOut]
    exit_photos: list[PhotoOut]
    entry_note: str
    exit_note: str


class ComparisonSummary(BaseModel):
    worsened: int
    imputable: int
    wear: int


class ComparisonOut(BaseModel):
    entry_id: str
    exit_id: str
    deposit_cents: int
    items: list[ComparisonItem]
    summary: ComparisonSummary


class VerifyProblemOut(BaseModel):
    code: str
    detail: str
    seq: int | None = None
    photo_id: str | None = None


class VerifyPhotoOut(BaseModel):
    id: str
    sha256_stored: str
    ok: bool


class VerifyOut(BaseModel):
    inspection_id: str
    kind: InspectionKind
    status: InspectionStatus
    result: Literal["INTEGRO", "MANIPULADO", "NO_SELLADA"]
    event_count: int
    photo_count: int
    root_hash: str | None
    sealed_at: str | None
    qr_root_matches: bool | None
    problems: list[VerifyProblemOut]
    photos: list[VerifyPhotoOut]


class PhotoCheckOut(BaseModel):
    match: bool
    photo_id: str | None
    matched_on: Literal["ORIGINAL", "STORED"] | None


class PdfCheckOut(BaseModel):
    match: bool
    method: Literal["BYTES", "ROOT"] | None
    root_in_pdf: str | None


class SignatureRequestIn(In):
    consent_version: str
    others_informed: bool


class SignatureRequestOut(BaseModel):
    status: str
    consent_version: str
    consent_at: str
    attempts: int
    last_error: str | None
    signed_at: str | None
    signed_pdf_sha256: str | None
    signed_pdf_url: str | None
