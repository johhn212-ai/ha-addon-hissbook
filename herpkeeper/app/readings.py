"""Putting what a place should read next to what it does read.

Targets are stored in whole tenths and entities answer with whatever string
Home Assistant holds, so the comparison happens in one place rather than in
every template that shows a temperature.

Day and night ranges are both kept, and nothing here decides which one applies:
that would mean inventing a boundary between day and night that no keeper
agreed to. A reading counts as out of range only when it is outside everything
the place should ever read, which is a fact rather than an opinion.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entities import ResolvedEntity
from app.enums import EntityRole
from app.ha_client import EntityState, HomeAssistant, get_client
from app.models import Animal, ClimateTarget, Enclosure

# Roles whose reading is a measurement to be judged against a target. A switch
# being on is not high or low.
MEASURED: Final[frozenset[EntityRole]] = frozenset(
    {
        EntityRole.TEMP_WARM,
        EntityRole.TEMP_COOL,
        EntityRole.TEMP_AMBIENT,
        EntityRole.HUMIDITY,
    }
)


@dataclass(frozen=True)
class Reading:
    """One entity, what it reads, and whether that is where it should be."""

    role: EntityRole
    entity: ResolvedEntity
    state: EntityState | None
    target: ClimateTarget | None = None

    @property
    def known(self) -> bool:
        """Whether Home Assistant gave a reading."""
        return self.state is not None and self.state.known

    @property
    def shown(self) -> str:
        """The reading with its unit, or a dash when there is none."""
        return self.state.shown() if self.state is not None else "—"

    @property
    def bounds(self) -> tuple[int | None, int | None]:
        """The widest range this place should ever read, in whole tenths."""
        if self.target is None:
            return None, None
        lows = [
            value
            for value in (self.target.day_min_tenths, self.target.night_min_tenths)
            if value is not None
        ]
        highs = [
            value
            for value in (self.target.day_max_tenths, self.target.night_max_tenths)
            if value is not None
        ]
        return (min(lows) if lows else None, max(highs) if highs else None)

    @property
    def verdict(self) -> str:
        """Where the reading sits: low, high, ok, or nothing to say."""
        if not self.known or self.role not in MEASURED or self.target is None:
            return "unknown"
        value = self.state.tenths if self.state else None
        if value is None:
            return "unknown"
        low, high = self.bounds
        if low is not None and value < low:
            return "low"
        if high is not None and value > high:
            return "high"
        return "ok"

    @property
    def wrong(self) -> bool:
        """Whether a keeper should go and look."""
        return self.verdict in {"low", "high"}


def targets_for(session: Session, enclosure: Enclosure) -> dict[EntityRole, ClimateTarget]:
    """Return the targets that apply, the enclosure's own before the species'."""
    by_role: dict[EntityRole, ClimateTarget] = {}
    animal = session.scalar(
        select(Animal).where(Animal.enclosure_id == enclosure.id, Animal.deleted_at.is_(None))
    )
    if animal is not None:
        for target in session.scalars(
            select(ClimateTarget).where(ClimateTarget.species_id == animal.species_id)
        ):
            by_role[target.role] = target
    for target in session.scalars(
        select(ClimateTarget).where(ClimateTarget.enclosure_id == enclosure.id)
    ):
        by_role[target.role] = target
    return by_role


def readings_for(
    session: Session,
    enclosure: Enclosure,
    entities: dict[EntityRole, ResolvedEntity],
    client: HomeAssistant | None = None,
) -> list[Reading]:
    """Return one row per entity that reaches this place, with its reading."""
    if not entities:
        return []
    source = client or get_client()
    states = source.states([entity.entity_id for entity in entities.values()])
    targets = targets_for(session, enclosure)
    return [
        Reading(
            role=role,
            entity=entity,
            state=states.get(entity.entity_id),
            target=targets.get(role),
        )
        for role, entity in entities.items()
    ]
