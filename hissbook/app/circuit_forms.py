"""Changing the electrical circuits a keeper wired, from the panel.

A circuit used to come only from the housing document, and the document only
ever adds. Wiring changes, though: a bimetal comes out, a cable becomes a mat,
a new terrarium gets its own breaker. These are the edits for that, so the
record follows the cabinet instead of the description it was first built from.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import CircuitKind
from app.models import Cabinet, Circuit, EntityBinding, Rack

REASON_NAME: Final[str] = "name"
REASON_TAKEN: Final[str] = "taken"
REASON_KIND: Final[str] = "kind"
REASON_WATTS: Final[str] = "watts"
REASON_TEMPERATURE: Final[str] = "temperature"
REASON_WHERE: Final[str] = "where"

MAX_NAME: Final[int] = 32
MAX_LABEL: Final[int] = 64
MAX_BREAKER: Final[int] = 32
MAX_NOTES: Final[int] = 2000
MAX_WATTS: Final[int] = 10_000
# A protective cut-out between 20 and 250 °C; anything else is a typing slip.
MIN_CUTOUT_TENTHS: Final[int] = 200
MAX_CUTOUT_TENTHS: Final[int] = 2500


class CircuitError(Exception):
    """A change that cannot be made, carrying the reason it was refused."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class CircuitForm:
    """What a keeper typed about one circuit."""

    name: str
    label: str | None
    kind: CircuitKind
    cabinet_id: int | None
    rack_id: int | None
    rated_w: int | None
    breaker: str | None
    bimetal_tenths_c: int | None
    thermal_fuse_tenths_c: int | None
    notes: str | None


def _text(raw: Any, limit: int) -> str:  # noqa: ANN401
    return str(raw or "").strip()[:limit]


def _watts(raw: Any) -> int | None:  # noqa: ANN401
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        value = int(text)
    except ValueError as error:
        raise CircuitError(REASON_WATTS) from error
    if not 1 <= value <= MAX_WATTS:
        raise CircuitError(REASON_WATTS)
    return value


def _cutout(raw: Any) -> int | None:  # noqa: ANN401
    text = str(raw or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise CircuitError(REASON_TEMPERATURE) from error
    tenths = int((value * 10).to_integral_value())
    if not MIN_CUTOUT_TENTHS <= tenths <= MAX_CUTOUT_TENTHS:
        raise CircuitError(REASON_TEMPERATURE)
    return tenths


def _where(session: Session, raw: Any) -> tuple[int | None, int | None]:  # noqa: ANN401
    """Read ``cabinet:3`` or ``rack:2`` into a cabinet and a rack id."""
    text = str(raw or "").strip()
    if not text:
        return None, None
    kind, _, number = text.partition(":")
    try:
        identifier = int(number)
    except ValueError as error:
        raise CircuitError(REASON_WHERE) from error
    if kind == "cabinet" and session.get(Cabinet, identifier) is not None:
        return identifier, None
    if kind == "rack" and session.get(Rack, identifier) is not None:
        return None, identifier
    raise CircuitError(REASON_WHERE)


def parse_circuit(session: Session, form: Any) -> CircuitForm:  # noqa: ANN401
    """Read one circuit out of a form, refusing anything that will not do."""
    name = _text(form.get("name"), MAX_NAME + 1)
    if not name or len(name) > MAX_NAME:
        raise CircuitError(REASON_NAME)
    try:
        kind = CircuitKind(str(form.get("kind") or ""))
    except ValueError as error:
        raise CircuitError(REASON_KIND) from error
    cabinet_id, rack_id = _where(session, form.get("where"))
    return CircuitForm(
        name=name,
        label=_text(form.get("label"), MAX_LABEL) or None,
        kind=kind,
        cabinet_id=cabinet_id,
        rack_id=rack_id,
        rated_w=_watts(form.get("rated_w")),
        breaker=_text(form.get("breaker"), MAX_BREAKER) or None,
        bimetal_tenths_c=_cutout(form.get("bimetal_c")),
        thermal_fuse_tenths_c=_cutout(form.get("thermal_fuse_c")),
        notes=_text(form.get("notes"), MAX_NOTES) or None,
    )


def save_circuit(session: Session, circuit: Circuit | None, form: CircuitForm) -> Circuit:
    """Write a new or a changed circuit, refusing a name another one already has."""
    clash = session.scalar(select(Circuit).where(Circuit.name == form.name))
    if clash is not None and (circuit is None or clash.id != circuit.id):
        raise CircuitError(REASON_TAKEN)
    if circuit is None:
        circuit = Circuit(name=form.name, kind=form.kind)
        session.add(circuit)
    circuit.name = form.name
    circuit.label = form.label
    circuit.kind = form.kind
    # A circuit feeds one thing. Moving it to a cabinet clears the rack and the
    # rest, so the single-target constraint holds after every edit.
    circuit.room_id = None
    circuit.compartment_id = None
    circuit.cabinet_id = form.cabinet_id
    circuit.rack_id = form.rack_id
    circuit.rated_w = form.rated_w
    circuit.breaker = form.breaker
    circuit.bimetal_tenths_c = form.bimetal_tenths_c
    circuit.thermal_fuse_tenths_c = form.thermal_fuse_tenths_c
    circuit.notes = form.notes
    session.flush()
    return circuit


def remove_circuit(session: Session, circuit: Circuit) -> None:
    """Take a circuit away, with the entities attached to it."""
    for binding in session.scalars(
        select(EntityBinding).where(EntityBinding.circuit_id == circuit.id)
    ):
        session.delete(binding)
    session.delete(circuit)
    session.flush()


__all__ = [
    "CircuitError",
    "CircuitForm",
    "parse_circuit",
    "remove_circuit",
    "save_circuit",
]
