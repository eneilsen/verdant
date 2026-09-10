"""App settings: connection config + preferences, with a live connection test."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.schemas import SettingsRead, SettingsUpdate, TestConnectionRequest
from app.services import settings_service
from app.services.controller_manager import get_manager

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsRead)
def read_settings() -> SettingsRead:
    return SettingsRead(**settings_service.get_public())


@router.patch("", response_model=SettingsRead)
async def update_settings(update: SettingsUpdate) -> SettingsRead:
    """Persist changes, then reconnect the controller with the new config."""
    settings_service.update(update.model_dump(exclude_unset=True))
    await get_manager().reconnect()
    return SettingsRead(**settings_service.get_public())


@router.post("/test")
async def test_connection(req: TestConnectionRequest) -> dict:
    """Try credentials without saving. Falls back to saved creds if omitted."""
    host = req.host
    password = req.password
    if not host or not password:
        cfg = settings_service.get_effective()
        host = host or cfg.controller_host
        password = password or cfg.controller_password
    if not host or not password:
        raise HTTPException(status_code=400, detail="No host/password to test")
    return await get_manager().test_connection(host, password)
