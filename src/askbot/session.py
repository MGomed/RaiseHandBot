from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def is_valid_timezone(tz_name: str) -> bool:
    try:
        ZoneInfo(tz_name)
        return True
    except ZoneInfoNotFoundError:
        return False


def current_session_start(chat_tz: str, now: datetime | None = None) -> datetime:
    """Return UTC datetime of monday 00:00 in chat's local timezone for the current week."""
    tz = ZoneInfo(chat_tz)
    now_utc = now or datetime.now(tz=timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    local_now = now_utc.astimezone(tz)
    monday_local = (local_now - timedelta(days=local_now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return monday_local.astimezone(timezone.utc)


def format_session_label(session_start_utc: datetime, chat_tz: str) -> str:
    tz = ZoneInfo(chat_tz)
    local_start = session_start_utc.astimezone(tz)
    local_end = local_start + timedelta(days=6)
    return f"{local_start.strftime('%d.%m.%Y')} – {local_end.strftime('%d.%m.%Y')}"
