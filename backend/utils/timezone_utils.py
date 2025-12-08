from __future__ import annotations

from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))


def _coerce_datetime(value: datetime | None) -> datetime | None:
    """Coerce datetime to IST. Treats naive datetimes as IST (not UTC) since we store IST-naive."""
    if value is None:
        return None
    if value.tzinfo is None:
        # Treat naive datetime as IST (since we store IST-naive datetimes in DB)
        value = value.replace(tzinfo=IST)
    else:
        # Convert aware datetime to IST
        value = value.astimezone(IST)
    return value


def ist_isoformat(value: datetime | None) -> str | None:
    """Return an ISO-8601 string in Asia/Kolkata time."""
    coerced = _coerce_datetime(value)
    return coerced.isoformat() if coerced else None


def ist_now() -> datetime:
    """Return current datetime (with both date and time) in Asia/Kolkata timezone."""
    return datetime.now(IST)


def ensure_ist_aware(dt: datetime | None) -> datetime | None:
    """Ensure a datetime is IST-aware. If naive, treat as IST. If aware, convert to IST."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        # Treat naive datetime as IST (since we store IST-naive datetimes in DB)
        return dt.replace(tzinfo=IST)
    else:
        # Convert aware datetime to IST
        return dt.astimezone(IST)

