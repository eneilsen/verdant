"""Verdant backend entrypoint.

Wires the FastAPI app: DB init, controller manager, a background poll loop that
keeps live status fresh and reconciles run history, and the REST routers.

Run:  uvicorn app.main:app --reload
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    routes_backup,
    routes_control,
    routes_drip,
    routes_logs,
    routes_schedules,
    routes_settings,
    routes_status,
    routes_usage,
    routes_zones,
)
from app.core.config import get_settings
from app.core.db import init_db
from app.core.log_buffer import install_log_buffer
from app.scheduler.engine import init_scheduler
from app.services.controller_manager import init_manager

logging.basicConfig(level=logging.INFO)
install_log_buffer(level=logging.INFO)
_LOGGER = logging.getLogger("verdant")

settings = get_settings()


async def _poll_loop(app: FastAPI) -> None:
    manager = app.state.manager
    interval = max(5, settings.controller_poll_seconds)
    while True:
        try:
            await manager.poll_once()
        except Exception:  # keep the loop alive no matter what
            _LOGGER.exception("poll_once failed")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    manager = init_manager(settings)
    app.state.manager = manager
    await manager.connect()  # tolerant: app boots even if controller is offline

    scheduler = init_scheduler(manager)
    app.state.scheduler = scheduler
    await scheduler.start()

    poll_task = asyncio.create_task(_poll_loop(app), name="verdant-poll")
    try:
        yield
    finally:
        poll_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poll_task
        await scheduler.stop()
        await manager.close()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

# Only used in dev, where the frontend runs as its own Vite server on 5173
# and proxies /api same-origin from the browser's point of view. In
# production (Docker) the frontend is served by *this* app -- see below --
# so requests are same-origin and this middleware is simply inert.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_status.router)
app.include_router(routes_zones.router)
app.include_router(routes_control.router)
app.include_router(routes_settings.router)
app.include_router(routes_schedules.router)
app.include_router(routes_drip.router)
app.include_router(routes_usage.router)
app.include_router(routes_backup.router)
app.include_router(routes_logs.router)

# Serve the built frontend if present (production / Docker: the image copies
# the Vite build to backend/static). In local dev there's no static dir --
# run `npm run dev` separately instead -- so this stays inert and "/" falls
# back to a small JSON health/info response.
_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

if _STATIC_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=_STATIC_DIR / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    async def spa_index() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")
else:

    @app.get("/")
    async def root() -> dict:
        return {"app": settings.app_name, "docs": "/docs"}
