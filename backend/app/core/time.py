from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Horodatage UTC « aware » — toutes les dates persistées sont en UTC."""
    return datetime.now(UTC)


def ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
