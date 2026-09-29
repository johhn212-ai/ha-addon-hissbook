"""The counts beside Reminders and Upkeep in the menu.

A count in the menu is only worth having if it says the same as the page it
points at: Reminders counts what its page lists under "now", Upkeep counts
what is overdue or coming up, as the overview does. Working that out means
walking the feeding plan and every part, which is too much to do again for
every page a keeper opens, so the answer is kept and worked out afresh only
when something has been written to the database, when the minute turns
(a reminder of the keeper's own falls due at a time of day), or when the
add-on is pointed at another database.

Nothing here may stop a page from being shown. A database that cannot be read
- one being restored, or one whose migration failed - gives no counts at all.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final

from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import reminders, upkeep
from app.db import session_scope
from app.i18n import local_day
from app.settings import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Badges:
    """How many things wait behind each menu entry that counts them."""

    reminders: int = 0
    upkeep: int = 0

    @property
    def total(self) -> int:
        """Everything waiting, for the one button a phone shows for both."""
        return self.reminders + self.upkeep

    def get(self, section: str) -> int:
        """Return the count for a menu entry, zero for one that is not counted."""
        return int(getattr(self, section, 0)) if section in COUNTED else 0


# The menu entries that carry a count; named as navigation names its sections.
COUNTED: Final[frozenset[str]] = frozenset({"reminders", "upkeep"})
NONE: Final[Badges] = Badges()

_lock = threading.Lock()
_written = 0
_kept: tuple[tuple[str, int, str], Badges] | None = None


def _note_write(_session: Session, _context: Any) -> None:  # noqa: ANN401
    """Remember that the database has changed, so the next count is worked out anew."""
    global _written
    with _lock:
        _written += 1


# Every session of the application writes through a flush, whatever the router.
event.listen(Session, "after_flush", _note_write)


def count(session: Session, now: datetime | None = None) -> Badges:
    """Work the counts out from the database."""
    moment = now or datetime.now(UTC)
    return Badges(
        reminders=len(reminders.gather(session, moment)),
        upkeep=len(upkeep.due_now(session, local_day(moment))),
    )


def current(now: datetime | None = None) -> Badges:
    """Return the counts, worked out afresh only when they may have changed."""
    global _kept
    moment = now or datetime.now(UTC)
    with _lock:
        key = (str(get_settings().database_path), _written, moment.strftime("%Y-%m-%dT%H:%M"))
        if _kept is not None and _kept[0] == key:
            return _kept[1]
    try:
        with session_scope() as session:
            found = count(session, moment)
    except (SQLAlchemyError, OSError):
        logger.debug("The menu counts could not be worked out", exc_info=True)
        return NONE
    with _lock:
        # Kept under the key read before counting: a write made meanwhile
        # has moved the counter on, so the next page counts again.
        _kept = (key, found)
    return found


def forget() -> None:
    """Drop the kept counts, for a test that changes the clock or the database."""
    global _kept
    with _lock:
        _kept = None


__all__ = ["COUNTED", "NONE", "Badges", "count", "current", "forget"]
