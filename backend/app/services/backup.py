"""Full-database backup/restore as a single portable JSON document.

Everything the app stores lives in one SQLite file, but backing that up at
the file level would mean pausing the live app (or risking a half-written
copy of a file it has open). Exporting at the ORM level instead means the
app never needs to stop, the format is human-inspectable, and an import
that hits an unrecognized field (a newer backup on an older app) fails soft
rather than crashing.

The controller password is deliberately never included, on either side. A
backup file is something people drop in cloud storage or email themselves
-- it shouldn't become a secret-bearing artifact. Re-enter the password in
Settings (or set CONTROLLER_PASSWORD in .env) after restoring.
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any, get_args

from sqlmodel import Session, select

from app.models import (
    AppSetting,
    DripSegment,
    RunEvent,
    Schedule,
    ScheduleZone,
    User,
    UtilityBill,
    Zone,
)

BACKUP_VERSION = 1

# Declared parents-first: restore wipes in reverse (children first, so no FK
# references a row that's already gone) and reloads in this order (parents
# before the children that point at them).
_TABLES: list[tuple[str, type]] = [
    ("zones", Zone),
    ("schedules", Schedule),
    ("utility_bills", UtilityBill),
    ("users", User),
    ("app_settings", AppSetting),
    ("schedule_zones", ScheduleZone),
    ("drip_segments", DripSegment),
    ("run_events", RunEvent),
]


class BackupImportError(Exception):
    """A backup file is malformed or from an incompatible version."""


def _coerce_field(annotation: Any, value: Any) -> Any:
    """Undo JSON-mode serialization for one field.

    SQLModel table models (table=True) skip Pydantic's usual validate-on-
    construct step -- unlike plain Pydantic models, passing a JSON string
    for a `datetime` field does NOT get parsed back into a real datetime;
    it's stored verbatim and SQLAlchemy's sqlite dialect then rejects it as
    a bind parameter at flush time. So dates/times need parsing back by
    hand here, driven by each field's actual annotation.
    """
    if value is None:
        return None
    args = get_args(annotation)
    if args:
        non_none = [a for a in args if a is not type(None)]
        annotation = non_none[0] if non_none else annotation
    if isinstance(value, str):
        if annotation is datetime:
            return datetime.fromisoformat(value)
        if annotation is date:
            return date.fromisoformat(value)
        if annotation is time:
            return time.fromisoformat(value)
    return value


def _coerce_row(model: type, raw: dict) -> dict:
    fields = model.model_fields
    return {
        key: _coerce_field(fields[key].annotation if key in fields else None, value)
        for key, value in raw.items()
    }


def export_backup(session: Session) -> dict[str, Any]:
    tables: dict[str, list[dict]] = {}
    for name, model in _TABLES:
        rows = session.exec(select(model)).all()
        dumped = [row.model_dump(mode="json") for row in rows]
        if name == "app_settings":
            for row in dumped:
                row["controller_password"] = None
        tables[name] = dumped
    return {
        "app": "Verdant",
        "version": BACKUP_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "tables": tables,
    }


def import_backup(session: Session, data: dict[str, Any]) -> dict[str, int]:
    """Replace everything in the DB with the backup's contents.

    All-or-nothing: validated before anything is touched, and rolled back
    on any error partway through so a bad backup can't leave a half-wiped
    database behind.
    """
    if not isinstance(data, dict):
        raise BackupImportError("Not a valid backup file")
    if data.get("version") != BACKUP_VERSION:
        raise BackupImportError(
            f"Unsupported backup version {data.get('version')!r} (expected {BACKUP_VERSION})"
        )
    tables = data.get("tables")
    if not isinstance(tables, dict):
        raise BackupImportError("Malformed backup: missing 'tables'")

    try:
        for name, model in reversed(_TABLES):
            for row in session.exec(select(model)).all():
                session.delete(row)
        session.flush()

        counts: dict[str, int] = {}
        for name, model in _TABLES:
            rows = tables.get(name, [])
            if not isinstance(rows, list):
                raise BackupImportError(f"Malformed backup: '{name}' is not a list")
            for raw in rows:
                fields = _coerce_row(model, raw)
                if name == "app_settings":
                    fields.pop("controller_password", None)
                session.add(model(**fields))
            counts[name] = len(rows)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return counts
