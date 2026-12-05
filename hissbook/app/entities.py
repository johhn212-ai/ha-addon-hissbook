"""Resolving which Home Assistant entity applies to a place in the housing.

A keeper wires sensors where they measure, not once per box. One probe on a
shelf covers the three boxes on it; one hygrometer in the room covers
everything until something nearer overrides it. Reading a box therefore walks
outwards — box, shelf, column, rack, compartment, cabinet, room — and the first
attachment found for a role wins.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session

from app.enums import EntityRole, EntityScope
from app.models import Cabinet, Compartment, Enclosure, EntityBinding, Rack

# Most specific first. The list is the resolution order, so adding a scope in
# the middle changes which attachment wins and nothing else.
SCOPE_ORDER: Final[tuple[EntityScope, ...]] = (
    EntityScope.ENCLOSURE,
    EntityScope.SHELF,
    EntityScope.COLUMN,
    EntityScope.RACK,
    EntityScope.COMPARTMENT,
    EntityScope.CABINET,
    EntityScope.ROOM,
)


@dataclass(frozen=True)
class ResolvedEntity:
    """One entity that applies to a place, and where it was attached."""

    role: EntityRole
    entity_id: str
    scope: EntityScope
    label: str | None

    @property
    def inherited(self) -> bool:
        """Whether the entity was attached further out than this place."""
        return self.scope is not EntityScope.ENCLOSURE


@dataclass(frozen=True)
class Chain:
    """Everything an enclosure sits inside, from the enclosure outwards."""

    enclosure: Enclosure
    rack: Rack | None = None
    compartment: Compartment | None = None
    cabinet: Cabinet | None = None
    room_id: int | None = None


def chain_of(session: Session, enclosure: Enclosure) -> Chain:
    """Walk outwards from an enclosure and collect what encloses it."""
    rack = session.get(Rack, enclosure.rack_id) if enclosure.rack_id is not None else None

    compartment: Compartment | None = None
    if rack is not None:
        compartment = session.scalar(select(Compartment).where(Compartment.rack_id == rack.id))
    if compartment is None:
        compartment = session.scalar(
            select(Compartment).where(Compartment.enclosure_id == enclosure.id)
        )

    cabinet = session.get(Cabinet, compartment.cabinet_id) if compartment is not None else None

    room_id = enclosure.room_id
    if cabinet is not None and cabinet.room_id is not None:
        room_id = cabinet.room_id
    elif rack is not None and rack.room_id is not None:
        room_id = rack.room_id

    return Chain(
        enclosure=enclosure, rack=rack, compartment=compartment, cabinet=cabinet, room_id=room_id
    )


def _clauses(chain: Chain) -> list[ColumnElement[bool]]:
    enclosure = chain.enclosure
    clauses: list[ColumnElement[bool]] = [
        (EntityBinding.scope == EntityScope.ENCLOSURE)
        & (EntityBinding.enclosure_id == enclosure.id)
    ]
    if chain.rack is not None:
        clauses.append(
            (EntityBinding.scope == EntityScope.RACK) & (EntityBinding.rack_id == chain.rack.id)
        )
        if enclosure.shelf is not None:
            clauses.append(
                (EntityBinding.scope == EntityScope.SHELF)
                & (EntityBinding.rack_id == chain.rack.id)
                & (EntityBinding.shelf == enclosure.shelf)
            )
        if enclosure.column is not None:
            clauses.append(
                (EntityBinding.scope == EntityScope.COLUMN)
                & (EntityBinding.rack_id == chain.rack.id)
                & (EntityBinding.column == enclosure.column)
            )
    if chain.compartment is not None:
        clauses.append(
            (EntityBinding.scope == EntityScope.COMPARTMENT)
            & (EntityBinding.compartment_id == chain.compartment.id)
        )
    if chain.cabinet is not None:
        clauses.append(
            (EntityBinding.scope == EntityScope.CABINET)
            & (EntityBinding.cabinet_id == chain.cabinet.id)
        )
    if chain.room_id is not None:
        clauses.append(
            (EntityBinding.scope == EntityScope.ROOM) & (EntityBinding.room_id == chain.room_id)
        )
    return clauses


def resolve_for_enclosure(
    session: Session, enclosure: Enclosure
) -> dict[EntityRole, ResolvedEntity]:
    """Return the entities that apply to one enclosure, nearest attachment first."""
    chain = chain_of(session, enclosure)
    clauses = _clauses(chain)
    condition = clauses[0]
    for clause in clauses[1:]:
        condition = condition | clause

    ranking = {scope: index for index, scope in enumerate(SCOPE_ORDER)}
    resolved: dict[EntityRole, ResolvedEntity] = {}
    for binding in session.scalars(select(EntityBinding).where(condition)):
        current = resolved.get(binding.role)
        if current is not None and ranking[current.scope] <= ranking[binding.scope]:
            continue
        resolved[binding.role] = ResolvedEntity(
            role=binding.role,
            entity_id=binding.entity_id,
            scope=binding.scope,
            label=binding.label,
        )
    return resolved


def attach_to_shelves(
    session: Session,
    rack: Rack,
    shelves: list[int],
    role: EntityRole,
    entity_id: str,
    label: str | None = None,
) -> list[EntityBinding]:
    """Attach one entity to several shelves of a rack in one go.

    A heating zone usually spans a run of shelves rather than one. Rather than
    a table for zones, the same entity is attached to each shelf it covers,
    which resolves correctly on every box and still lets one shelf be
    overridden later.
    """
    created: list[EntityBinding] = []
    for shelf in sorted(set(shelves)):
        binding = EntityBinding(
            scope=EntityScope.SHELF,
            rack_id=rack.id,
            shelf=shelf,
            role=role,
            entity_id=entity_id,
            label=label,
        )
        session.add(binding)
        created.append(binding)
    session.flush()
    return created
