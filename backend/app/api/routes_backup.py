"""Full-database backup/restore, so losing the Pi doesn't mean starting over."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from sqlmodel import Session

from app.core.db import get_session
from app.scheduler.engine import get_scheduler
from app.services.backup import BackupImportError, export_backup, import_backup
from app.services.controller_manager import get_manager

router = APIRouter(prefix="/api/backup", tags=["backup"])


@router.get("/export")
def export_backup_route(session: Session = Depends(get_session)) -> Response:
    data = export_backup(session)
    filename = f"verdant-backup-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.json"
    return Response(
        content=json.dumps(data, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import")
async def import_backup_route(
    payload: dict = Body(...), session: Session = Depends(get_session)
) -> dict:
    # Drop any pending scheduled zones -- purely in-memory, no hardware I/O.
    # Restoring data must work even if the controller is unreachable (e.g.
    # exactly the "just got a new Pi, haven't reconnected it yet" scenario),
    # so this deliberately does NOT try to stop a running zone on real
    # hardware -- that's a separate concern from replacing the database.
    get_scheduler().clear_queue()
    try:
        counts = import_backup(session, payload)
    except BackupImportError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    # Best-effort: pick up any restored host/demo_mode/timezone. Never
    # raises (ControllerManager.connect() swallows its own errors), but
    # nothing here should depend on it succeeding either way.
    await get_manager().reconnect()
    return {"ok": True, "restored": counts}
