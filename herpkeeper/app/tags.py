"""Tags Home Assistant reads: one NFC sticker or QR code per animal and per place.

The code printed on a label so far is ``HK:PR-0001``, which only the box at
the top of the add-on understands. A phone does not: its camera sees text and
its NFC reader sees nothing it can open. Home Assistant's companion app, on
Android and on iPhone alike, does understand one kind of tag - an address of
the form ``https://www.home-assistant.io/tag/<id>`` - and turns a scan of it,
by NFC or by the camera, into a ``tag_scanned`` event with the id and the phone
that read it. The add-on listens for those events (see ``app.tag_listener``)
and answers on the phone that scanned.

So a tag is that address, with an id made from the row's ``sync_id``: it does
not change when the animal is renamed or moved, it survives a backup and an
export, and it is the same on every device the collection is ever copied to.
The ``hk-a-`` and ``hk-p-`` prefixes say whether it is an animal or a place
and keep the add-on's tags apart from any other tag in the house.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Animal, Colony, Enclosure

TAG_BASE: Final[str] = "https://www.home-assistant.io/tag/"
ANIMAL_PREFIX: Final[str] = "hk-a-"
PLACE_PREFIX: Final[str] = "hk-p-"
COLONY_PREFIX: Final[str] = "hk-c-"
_UUID: Final[str] = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
TAG_PATTERN: Final[re.Pattern[str]] = re.compile(rf"(hk-[apc]-{_UUID})", re.IGNORECASE)


@dataclass(frozen=True)
class Tagged:
    """What a tag points at: an animal, a place or a feeder colony, one of them."""

    animal: Animal | None = None
    place: Enclosure | None = None
    colony: Colony | None = None

    @property
    def name(self) -> str:
        """What a notification calls it."""
        if self.animal is not None:
            return (
                f"{self.animal.name} ({self.animal.uid})" if self.animal.name else self.animal.uid
            )
        if self.colony is not None:
            return self.colony.name
        return self.place.name if self.place is not None else ""


def tag_id_for(subject: Animal | Enclosure | Colony) -> str:
    """Return the tag id of an animal, a place or a feeder colony."""
    if isinstance(subject, Animal):
        prefix = ANIMAL_PREFIX
    elif isinstance(subject, Colony):
        prefix = COLONY_PREFIX
    else:
        prefix = PLACE_PREFIX
    return f"{prefix}{subject.sync_id.lower()}"


def tag_url(tag_id: str) -> str:
    """Return the address a tag carries, which the companion app opens."""
    return f"{TAG_BASE}{tag_id}"


def parse(raw: str | None) -> str | None:
    """Return the tag id in a scanned or typed text, or None.

    Accepts the bare id, the whole address, or the address with anything the
    phone or a scanner wrapped round it.
    """
    found = TAG_PATTERN.search(raw or "")
    return found.group(1).lower() if found else None


def resolve(session: Session, raw: str | None) -> Tagged | None:
    """Return what a tag points at, if this collection has it."""
    tag_id = parse(raw)
    if tag_id is None:
        return None
    sync_id = tag_id[len(ANIMAL_PREFIX) :]
    if tag_id.startswith(ANIMAL_PREFIX):
        animal = session.scalar(
            select(Animal).where(Animal.sync_id == sync_id, Animal.deleted_at.is_(None))
        )
        return Tagged(animal=animal) if animal is not None else None
    if tag_id.startswith(COLONY_PREFIX):
        colony = session.scalar(select(Colony).where(Colony.sync_id == sync_id))
        return Tagged(colony=colony) if colony is not None else None
    place = session.scalar(select(Enclosure).where(Enclosure.sync_id == sync_id))
    return Tagged(place=place) if place is not None else None


__all__ = ["TAG_BASE", "Tagged", "parse", "resolve", "tag_id_for", "tag_url"]
