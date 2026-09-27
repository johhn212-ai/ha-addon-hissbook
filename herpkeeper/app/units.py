"""Reading back the whole numbers the database stores.

Temperatures, humidities and the factors of a housing rule are stored as whole
tenths, so nothing is lost to a binary float. Everything that shows one to a
keeper goes through here, which is also the only place that knows a comma is
the decimal separator in one language and a full stop in another.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Final

from app.i18n import N_, format_decimal, gettext

NOT_SET: Final[str] = N_("not set")
RANGE: Final[str] = N_("{low} to {high}")


def tenths(value: int | None) -> str | None:
    """Format whole tenths as a number in the current language."""
    if value is None:
        return None
    return format_decimal(Decimal(value) / 10)


def range_label(low: int | None, high: int | None) -> str:
    """Format a target range, however much of it is known."""
    low_text = tenths(low)
    high_text = tenths(high)
    if low_text and high_text:
        return gettext(RANGE).format(low=low_text, high=high_text)
    if low_text:
        return f"≥ {low_text}"
    if high_text:
        return f"≤ {high_text}"
    return gettext(NOT_SET)


def area_cm2(width_mm: int | None, depth_mm: int | None) -> int | None:
    """Return a floor area in whole square centimetres, or None if unknown."""
    if not width_mm or not depth_mm:
        return None
    return round(width_mm * depth_mm / 100)


def millimetres(value: int | None) -> str | None:
    """Format a length in millimetres, grouped in the current language."""
    if value is None:
        return None
    return format_decimal(Decimal(value))
