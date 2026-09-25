"""An in-memory ring buffer of recent log records, exposed via the API.

The point: once this runs headless on a Pi, SSHing in and tailing a file is
real friction for casual debugging. Attaching this handler to the root
logger means every `logging.getLogger(__name__)` call anywhere in the app
shows up in the UI in near real time, with zero extra plumbing per module.

Trade-off, stated plainly: this is in-memory only. A restart (redeploy,
crash, `docker compose up --build`) clears it. That's the right trade for
"watch what's happening right now without a terminal" -- if persistent
history across restarts is ever needed, that's a separate, bigger feature
(file-based logging + rotation + a mounted volume), not this.
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone
from typing import Any

_LEVEL_RANK: dict[str, int] = {
    "DEBUG": 10,
    "INFO": 20,
    "WARNING": 30,
    "ERROR": 40,
    "CRITICAL": 50,
}


class RingBufferHandler(logging.Handler):
    def __init__(self, capacity: int = 2000) -> None:
        super().__init__()
        self._entries: deque[dict[str, Any]] = deque(maxlen=capacity)
        self._seq = 0
        # Only used for its formatException() helper -- no format string
        # needed since we build the entry dict from the record ourselves.
        self._exc_formatter = logging.Formatter()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = record.getMessage()
            if record.exc_info:
                message += "\n" + self._exc_formatter.formatException(record.exc_info)
            self._seq += 1
            self._entries.append(
                {
                    "seq": self._seq,
                    "time": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": message,
                }
            )
        except Exception:  # noqa: BLE001 -- a logging handler must never raise
            pass

    def get_entries(
        self,
        since: int = 0,
        level: str | None = None,
        q: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        items = list(self._entries)
        if since:
            items = [e for e in items if e["seq"] > since]
        if level:
            min_rank = _LEVEL_RANK.get(level.upper(), 0)
            items = [e for e in items if _LEVEL_RANK.get(e["level"], 0) >= min_rank]
        if q:
            needle = q.lower()
            items = [
                e for e in items if needle in e["message"].lower() or needle in e["logger"].lower()
            ]
        if limit:
            items = items[-limit:]
        return items

    def clear(self) -> None:
        self._entries.clear()


_buffer = RingBufferHandler()


def get_log_buffer() -> RingBufferHandler:
    return _buffer


def install_log_buffer(level: int = logging.INFO) -> None:
    """Attach the buffer to the root logger. Call once at startup."""
    _buffer.setLevel(level)
    logging.getLogger().addHandler(_buffer)
    # Uvicorn's own loggers default to propagate=False, so root alone misses
    # server-level messages -- including an unhandled exception in a route,
    # exactly what's most useful to catch while debugging. uvicorn.access is
    # deliberately skipped: it would log every request (several a second,
    # just from this app's own background polling) and drown out everything
    # else in a 2000-entry buffer.
    logging.getLogger("uvicorn.error").addHandler(_buffer)
