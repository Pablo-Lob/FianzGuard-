"""Viviendas, invitaciones y alta de inspecciones."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Request
from sqlalchemy import select, update

from app import schemas
from app.clock import format_ts, now_ts
from app.db import begin_write
from app.deps import Context, Ctx, CurrentUser
from app.errors import ApiError, not_found
from app.models import Inspection, Invitation, Property, PropertyMember, User, new_id
from app.services.inspections import create_inspection, detail, membership, progress_of, room_tree

router = APIRouter()

INVITATION_DAYS = 7


def _summary(ctx: Ctx, inspection: Inspection | None) -> schemas.InspectionSummary | None:
    if inspection is None:
        return None
    return schemas.InspectionSummary(
        id=inspection.id,
        kind=inspection.kind,
        status=inspection.status,
        progress=progress_of(room_tree(ctx.db, inspection.id)),
        created_at=inspection.created_at,
        closed_at=inspection.closed_at,
    )


def _property_fields(ctx: Ctx, prop: Property, role: str) -> dict:
    query = select(Inspection).where(Inspection.property_id == prop.id)
    by_kind = {i.kind: i for i in ctx.db.scalars(query)}
    return {
        "id": prop.id,
        "reference": prop.reference,
        "address": prop.address,
        "my_role": role,
        "entry": _summary(ctx, by_kind.get("ENTRADA")),
        "exit": _summary(ctx, by_kind.get("SALIDA")),
    }


def _property_detail(ctx: Ctx, property_id: str, user_id: str) -> schemas.PropertyDetail:
    role = membership(ctx.db, property_id, user_id).role
    prop = ctx.db.get(Property, property_id)
    query = (
        select(PropertyMember, User.display_name)
        .join(User, User.id == PropertyMember.user_id)
        .where(PropertyMember.property_id == property_id)
        .order_by(PropertyMember.role)
    )
    return schemas.PropertyDetail(
        **_property_fields(ctx, prop, role),
        contract_start=prop.contract_start,
        deposit_cents=prop.deposit_cents,
        members=[
            schemas.Member(user_id=m.user_id, display_name=name, role=m.role) for m, name in ctx.db.execute(query)
        ],
    )


@router.get("/properties")
def list_properties(ctx: Context, user: CurrentUser) -> list[schemas.PropertySummary]:
    query = (
        select(Property, PropertyMember.role)
        .join(PropertyMember, PropertyMember.property_id == Property.id)
        .where(PropertyMember.user_id == user.id)
        .order_by(Property.created_at.desc(), Property.id)
    )
    rows = ctx.db.execute(query).all()
    return [schemas.PropertySummary(**_property_fields(ctx, prop, role)) for prop, role in rows]


@router.post("/properties", status_code=201)
def create_property(body: schemas.PropertyIn, ctx: Context, user: CurrentUser) -> schemas.PropertyDetail:
    user_id = user.id
    prop = Property(
        id=new_id(),
        address=body.address,
        reference=body.reference,
        contract_start=body.contract_start,
        deposit_cents=body.deposit_cents,
        created_by=user_id,
        created_at=now_ts(),
    )
    begin_write(ctx.db)
    ctx.db.add(prop)
    ctx.db.flush()
    ctx.db.add(PropertyMember(property_id=prop.id, user_id=user_id, role=body.role))
    ctx.db.commit()
    return _property_detail(ctx, prop.id, user_id)


@router.get("/properties/{property_id}")
def get_property(property_id: str, ctx: Context, user: CurrentUser) -> schemas.PropertyDetail:
    return _property_detail(ctx, property_id, user.id)


def _role_taken() -> ApiError:
    return ApiError(409, "ROLE_TAKEN", "Ese papel ya está ocupado en la vivienda.")


def _taken_roles(ctx: Ctx, property_id: str) -> set[str]:
    query = select(PropertyMember.role).where(PropertyMember.property_id == property_id)
    return set(ctx.db.scalars(query))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/properties/{property_id}/invitations", status_code=201)
def create_invitation(property_id: str, ctx: Context, user: CurrentUser) -> schemas.InvitationOut:
    user_id = user.id
    begin_write(ctx.db)
    mine = membership(ctx.db, property_id, user_id).role
    role = "CASERO" if mine == "INQUILINO" else "INQUILINO"
    if role in _taken_roles(ctx, property_id):
        raise _role_taken()
    token = secrets.token_urlsafe(32)
    expires_at = format_ts(datetime.now(UTC) + timedelta(days=INVITATION_DAYS))
    ctx.db.add(
        Invitation(
            property_id=property_id,
            role=role,
            token_hash=_token_hash(token),
            created_by=user_id,
            expires_at=expires_at,
        )
    )
    ctx.db.commit()
    url = f"{ctx.settings.public_base_url.rstrip('/')}/#/invite/{token}"
    return schemas.InvitationOut(token=token, url=url, role=role, expires_at=expires_at)


def _pending_invitation(ctx: Ctx, token: str) -> Invitation:
    query = select(Invitation).where(Invitation.token_hash == _token_hash(token))
    invitation = ctx.db.scalars(query).first()
    if invitation is None:
        raise not_found()
    if invitation.used_at is not None:
        raise ApiError(409, "INVITATION_USED", "La invitación ya se ha usado.")
    if invitation.expires_at <= now_ts():
        raise ApiError(410, "INVITATION_EXPIRED", "La invitación ha caducado.")
    return invitation


@router.get("/invitations/{token}")
def preview_invitation(token: str, ctx: Context) -> schemas.InvitationPreview:
    invitation = _pending_invitation(ctx, token)
    return schemas.InvitationPreview(
        property_reference=ctx.db.get(Property, invitation.property_id).reference,
        inviter_name=ctx.db.get(User, invitation.created_by).display_name,
        role=invitation.role,
        expires_at=invitation.expires_at,
    )


@router.post("/invitations/{token}/accept")
def accept_invitation(token: str, ctx: Context, user: CurrentUser) -> schemas.PropertyDetail:
    user_id = user.id
    begin_write(ctx.db)
    invitation = _pending_invitation(ctx, token)
    property_id, role = invitation.property_id, invitation.role
    if ctx.db.get(PropertyMember, (property_id, user_id)) or role in _taken_roles(ctx, property_id):
        raise _role_taken()
    claimed = ctx.db.execute(
        update(Invitation)
        .where(Invitation.id == invitation.id, Invitation.used_at.is_(None))
        .values(used_at=now_ts(), used_by=user_id)
    )
    if claimed.rowcount != 1:
        raise ApiError(409, "INVITATION_USED", "La invitación ya se ha usado.")
    ctx.db.add(PropertyMember(property_id=property_id, user_id=user_id, role=role))
    ctx.db.commit()
    return _property_detail(ctx, property_id, user_id)


@router.post("/properties/{property_id}/inspections", status_code=201)
def new_inspection(
    property_id: str, body: schemas.InspectionIn, request: Request, ctx: Context, user: CurrentUser
) -> schemas.InspectionDetail:
    inspection, role = create_inspection(ctx, property_id, user, body, request.app.state.templates)
    return detail(ctx, inspection, role)
