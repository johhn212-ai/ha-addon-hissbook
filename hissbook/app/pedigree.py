"""An animal's ancestry, three generations back.

The card has always named the parents. A breeder weighing a pairing wants to
see further: which grandparent a het came through, and whether the same animal
turns up on both sides - line breeding, which a keeper may do on purpose and
should never do by accident.

Three decisions shape the module.

*A gap is a slot, not an error.* A bought-in animal has no recorded parents,
and an animal bred at home has grandparents nobody wrote down. Every place on
the chart is there, and the ones nobody knows say so.

*One query per generation.* Fourteen ancestors are read in three round trips,
not fourteen, and their morph names in one more.

*Depth, not a visited set, ends the walk.* A record that makes an animal its own
grandparent is wrong, but it cannot make the walk loop: it stops after three
generations whatever the data says, and the repetition shows on the chart,
where the keeper can see it and put it right.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.animals import morph_names
from app.models import Animal

GENERATIONS: Final[int] = 3


@dataclass(frozen=True)
class Slot:
    """One place on the chart and the animal in it, if anyone recorded one.

    Places alternate sire, dam, sire, dam down each generation, so the sire's
    parents come before the dam's, as on any printed pedigree.
    """

    sire: bool
    animal: Animal | None
    morph: str
    repeats: int

    @property
    def known(self) -> bool:
        """Whether anyone recorded who fills this place."""
        return self.animal is not None

    @property
    def listed(self) -> bool:
        """Whether the ancestor still has a card to link to.

        A removed animal stays an ancestor - removing it from the list does not
        change who bred whom - but its card is gone.
        """
        return self.animal is not None and self.animal.deleted_at is None


@dataclass(frozen=True)
class Pedigree:
    """Parents, grandparents and great-grandparents, two, four and eight places."""

    generations: tuple[tuple[Slot, ...], ...]

    @property
    def known(self) -> int:
        """How many places are filled."""
        return sum(1 for row in self.generations for slot in row if slot.known)

    @property
    def repeated(self) -> bool:
        """Whether any animal fills more than one place."""
        return any(slot.repeats > 1 for row in self.generations for slot in row)


def _parents(children: list[Animal | None], found: dict[int, Animal]) -> list[Animal | None]:
    """Return the sire and the dam of each child in turn, None where unknown."""
    row: list[Animal | None] = []
    for child in children:
        if child is None:
            row.extend((None, None))
            continue
        for parent_id in (child.sire_id, child.dam_id):
            row.append(found.get(parent_id) if parent_id is not None else None)
    return row


def of(session: Session, animal: Animal) -> Pedigree:
    """Return the animal's pedigree, with every place present, known or not."""
    rows: list[list[Animal | None]] = []
    children: list[Animal | None] = [animal]
    for _ in range(GENERATIONS):
        wanted = {
            parent_id
            for child in children
            if child is not None
            for parent_id in (child.sire_id, child.dam_id)
            if parent_id is not None
        }
        found = (
            {row.id: row for row in session.scalars(select(Animal).where(Animal.id.in_(wanted)))}
            if wanted
            else {}
        )
        children = _parents(children, found)
        rows.append(children)

    counts = Counter(one.id for row in rows for one in row if one is not None)
    morphs = morph_names(session, sorted(counts))
    return Pedigree(
        generations=tuple(
            tuple(
                Slot(
                    sire=index % 2 == 0,
                    animal=one,
                    morph=morphs.get(one.id, "") if one is not None else "",
                    repeats=counts[one.id] if one is not None else 0,
                )
                for index, one in enumerate(row)
            )
            for row in rows
        )
    )
