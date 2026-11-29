"""What an animal's page says about it at a glance.

The figures a keeper looks for first when opening an animal: when it last
ate and when it is next due, when it last shed, and what it weighed last
with the change since the weighing before. Each is worked out the same way
as everywhere else in the add-on — the due day as the overview works it, a
refusal not counting as a meal — so the page and the overview never
disagree about the same animal.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.events import Weighing, last_fed, latest_shed, weight_series
from app.i18n import local_day
from app.models import Animal, Species
from app.overview import NOT_FED, Due, interval_for


@dataclass(frozen=True)
class Glance:
    """The few figures shown above everything else on an animal's page."""

    last_fed: datetime | None
    # None for an animal that is not fed any more, or whose species is unknown.
    feeding: Due | None
    last_shed: datetime | None
    # Where the last shed stuck; empty for a whole shed or none at all.
    shed_retained: tuple[str, ...]
    shed_incomplete: bool
    # When the blue phase now running began, or None.
    opaque_since: datetime | None
    weight: Weighing | None
    # Grams gained since the weighing before the last; None with fewer than two.
    weight_change: int | None

    @staticmethod
    def days_since(when: datetime | None, today: date) -> int | None:
        """Whole local days from an instant to today, as the overview counts them."""
        if when is None:
            return None
        return max(0, (today - local_day(when)).days)

    def due_in(self, today: date) -> int | None:
        """Days until the next feed is due: negative when late, None when unknown."""
        if self.feeding is None or self.feeding.due_on is None:
            return None
        return (self.feeding.due_on - today).days


def of(session: Session, animal: Animal, species: Species | None) -> Glance:
    """Return the figures at the top of an animal's page."""
    fed = last_fed(session, animal.id)
    shed, opaque = latest_shed(session, animal.id)
    weighings = weight_series(session, animal.id)
    feeding = None
    if species is not None and animal.status not in NOT_FED:
        feeding = Due(
            animal=animal,
            species=species,
            enclosure=None,
            last_fed=fed.ts if fed is not None else None,
            interval_days=interval_for(animal, species),
        )
    return Glance(
        last_fed=fed.ts if fed is not None else None,
        feeding=feeding,
        last_shed=shed.ts if shed is not None else None,
        shed_retained=tuple(shed.payload.get("retained") or ()) if shed is not None else (),
        shed_incomplete=shed is not None and not shed.payload.get("complete", True),
        opaque_since=opaque.ts if opaque is not None else None,
        weight=weighings[-1] if weighings else None,
        weight_change=(weighings[-1].grams - weighings[-2].grams if len(weighings) >= 2 else None),
    )


__all__ = ["Glance", "of"]
