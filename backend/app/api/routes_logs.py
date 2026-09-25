"""In-app log viewer.

Once this runs headless on a Pi, pulling logs off it (SSH, `docker logs`,
whatever) is real friction for casual debugging. This exposes the same
records the app already logs so you can watch them live in the UI instead.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Response

from app.api.schemas import LogEntryRead, LogsResponse
from app.core.log_buffer import get_log_buffer

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("", response_model=LogsResponse)
def get_logs(
    since: int = 0, level: str | None = None, q: str | None = None, limit: int = 500
) -> LogsResponse:
    entries = get_log_buffer().get_entries(since=since, level=level, q=q, limit=limit)
    return LogsResponse(entries=[LogEntryRead(**e) for e in entries])


@router.delete("")
def clear_logs() -> dict:
    get_log_buffer().clear()
    return {"ok": True}


@router.get("/download")
def download_logs(level: str | None = None, q: str | None = None) -> Response:
    entries = get_log_buffer().get_entries(level=level, q=q, limit=0)  # 0 = no cap
    lines = [f"{e['time']}  {e['level']:<8}  {e['logger']} - {e['message']}" for e in entries]
    filename = f"verdant-logs-{datetime.now(timezone.utc).strftime('%Y-%m-%d-%H%M%S')}.txt"
    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/plain",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
