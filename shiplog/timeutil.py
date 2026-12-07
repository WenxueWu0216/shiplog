from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def parse_dt(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp (GitHub or Jira style) into naive UTC."""
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    # Jira uses "+0000" without a colon.
    if len(text) > 5 and text[-5] in "+-" and text[-4:].isdigit() and ":" not in text[-5:]:
        text = f"{text[:-2]}:{text[-2:]}"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value[:10])


def week_start(value: date | datetime) -> date:
    d = value.date() if isinstance(value, datetime) else value
    return d - timedelta(days=d.weekday())


def in_week(value: datetime | None, start: date) -> bool:
    if value is None:
        return False
    return start <= value.date() < start + timedelta(days=7)


def utcnow() -> datetime:
    """Current time as naive UTC, matching how timestamps are stored."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
