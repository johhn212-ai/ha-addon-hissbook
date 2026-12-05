"""Column types that keep SQLite honest about money and time."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Dialect, String, TypeDecorator
from sqlalchemy.types import DateTime


class UtcDateTime(TypeDecorator[datetime]):
    """Store an instant as UTC and return it time zone aware.

    SQLite has no time zone support, so a naive value read back would silently
    be interpreted in local time. Every value is converted to UTC on the way in
    and tagged as UTC on the way out.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Convert an incoming value to naive UTC."""
        if value is None:
            return None
        if value.tzinfo is None:
            message = "datetime values must be time zone aware"
            raise ValueError(message)
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Tag a stored value as UTC."""
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


class Money(TypeDecorator[Decimal]):
    """Store a monetary amount as text so no cent is lost to binary floats."""

    impl = String(24)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> str | None:  # noqa: ANN401
        """Render the amount with two decimal places."""
        if value is None:
            return None
        return str(Decimal(str(value)).quantize(Decimal("0.01")))

    def process_result_value(self, value: str | None, dialect: Dialect) -> Decimal | None:
        """Parse the stored amount."""
        if value is None:
            return None
        return Decimal(value)
