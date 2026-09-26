"""App settings: connection config + preferences, with a live connection test."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.schemas import (
    DiscoverRequest,
    DiscoveredControllerRead,
    DiscoverResponse,
    SettingsRead,
    SettingsUpdate,
    TestConnectionRequest,
)
from app.rainbird.discovery import discover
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


@router.post("/discover", response_model=DiscoverResponse)
async def discover_controller(req: DiscoverRequest) -> DiscoverResponse:
    """Scan the server's LAN for a Rain Bird controller.

    Needs a password to fingerprint candidates with (falls back to the saved
    one). A subnet can be given explicitly if the auto-guessed /24 is wrong
    (e.g. a larger or differently-numbered home network).
    """
    password = req.password
    if not password:
        password = settings_service.get_effective().controller_password
    if not password:
        raise HTTPException(
            status_code=400, detail="Enter (or save) a controller password first"
        )
    subnet, candidates = await discover(password, req.subnet)
    return DiscoverResponse(
        subnet=subnet,
        candidates=[
            DiscoveredControllerRead(
                host=c.host,
                password_ok=c.password_ok,
                confidence=c.confidence,
                model_name=c.model_name,
                max_zones=c.max_zones,
                error=c.error,
            )
            for c in candidates
        ],
    )
