"""Effective app settings = DB overrides layered over environment/.env.

The AppSetting row (id=1) holds anything the user changed in the UI. Any field
left NULL there falls back to the .env-backed Settings. The controller password
is never returned to clients — only whether one is set.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session

from app.core.config import get_settings
from app.core.db import engine
from app.models import AppSetting


@dataclass(frozen=True)
class EffectiveConfig:
    controller_host: str | None
    controller_password: str | None
    demo_mode: bool
    timezone: str
    usage_tracking_enabled: bool


def _get_row(session: Session) -> AppSetting | None:
    return session.get(AppSetting, 1)


def _pick(row_val, env_val):
    return row_val if row_val is not None else env_val


def get_effective() -> EffectiveConfig:
    env = get_settings()
    with Session(engine) as session:
        row = _get_row(session)
    return EffectiveConfig(
        controller_host=_pick(getattr(row, "controller_host", None), env.controller_host)
        or None,
        controller_password=_pick(
            getattr(row, "controller_password", None), env.controller_password
        )
        or None,
        demo_mode=bool(_pick(getattr(row, "demo_mode", None), env.demo_mode)),
        timezone=_pick(getattr(row, "timezone", None), env.timezone) or env.timezone,
        usage_tracking_enabled=bool(
            _pick(getattr(row, "usage_tracking_enabled", None), env.usage_tracking_enabled)
        ),
    )


def get_public() -> dict:
    """Non-secret view for the API (password shown only as a boolean)."""
    e = get_effective()
    return {
        "controller_host": e.controller_host,
        "controller_password_set": bool(e.controller_password),
        "demo_mode": e.demo_mode,
        "timezone": e.timezone,
        "usage_tracking_enabled": e.usage_tracking_enabled,
    }


def update(fields: dict) -> None:
    """Upsert provided fields onto the settings row.

    `fields` should contain only keys the user actually submitted. An empty or
    None controller_password is ignored (keeps the existing one).
    """
    with Session(engine) as session:
        row = _get_row(session) or AppSetting(id=1)
        for key, value in fields.items():
            if key == "controller_password" and not value:
                continue  # don't clobber the saved password with a blank
            setattr(row, key, value)
        session.add(row)
        session.commit()
