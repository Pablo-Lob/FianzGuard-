"""Salud, plantillas y verificación pública (sin autenticación)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from app import schemas
from app.deps import Context, Upload, limit_public_verification
from app.services import verification

router = APIRouter()


@router.get("/health")
def health() -> schemas.HealthOut:
    return schemas.HealthOut()


@router.get("/templates")
def templates(request: Request) -> dict[str, Any]:
    return request.app.state.templates


@router.get("/public/verify/{inspection_id}", dependencies=[Depends(limit_public_verification)])
def verify(inspection_id: str, ctx: Context, r: str | None = None) -> schemas.VerifyOut:
    return verification.verify(ctx, inspection_id, r)


@router.post("/public/verify/{inspection_id}/photo", dependencies=[Depends(limit_public_verification)])
def verify_photo(inspection_id: str, data: Upload, ctx: Context) -> schemas.PhotoCheckOut:
    return verification.check_photo(ctx, inspection_id, data)


@router.post("/public/verify/{inspection_id}/pdf", dependencies=[Depends(limit_public_verification)])
def verify_pdf(inspection_id: str, data: Upload, ctx: Context) -> schemas.PdfCheckOut:
    return verification.check_pdf(ctx, inspection_id, data)
