"""Live controller status."""

from __future__ import annotations

from fastapi import APIRouter

from app.services.controller_manager import get_manager

router = APIRouter(prefix="/api", tags=["status"])


@router.get("/status")
async def get_status() -> dict:
    """Consolidated snapshot for the live dashboard (uses the last poll)."""
    return get_manager().status_snapshot()


@router.get("/health")
async def health() -> dict:
    return {"ok": True}
