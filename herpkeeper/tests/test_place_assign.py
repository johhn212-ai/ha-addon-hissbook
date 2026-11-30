"""Putting animals into a terrarium, a box or a rack from the place's own page."""

from __future__ import annotations

from http import HTTPStatus

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from app import place_assign
from app.db import session_scope
from app.enums import AnimalStatus, EnclosureKind, PlacementReason, Sex
from app.ingress import CSRF_COOKIE
from app.models import Animal, Enclosure, Placement, Rack, RackColumn, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _python(session: Session) -> Species:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species


def _animal(session: Session, uid: str, **values: object) -> Animal:
    fields: dict[str, object] = {"sex": Sex.FEMALE, "status": AnimalStatus.BREEDING, **values}
    animal = Animal(uid=uid, species_id=_python(session).id, **fields)
    session.add(animal)
    session.flush()
    return animal


def _rack(session: Session, name: str = "LP") -> tuple[Rack, list[Enclosure]]:
    rack = Rack(name=name, shelf_count=3)
    session.add(rack)
    session.flush()
    session.add(RackColumn(rack_id=rack.id, index=1, width_mm=600))
    boxes = []
    for shelf in (1, 2, 3):
        box = Enclosure(
            name=f"{name}-{shelf}",
            kind=EnclosureKind.RACK_BOX,
            rack_id=rack.id,
            shelf=shelf,
            column=1,
        )
        session.add(box)
        boxes.append(box)
    session.flush()
    return rack, boxes


def test_the_candidates_come_unplaced_first_then_the_species(seeded_session: Session) -> None:
    place = Enclosure(
        name="T9",
        kind=EnclosureKind.TERRARIUM,
        intended_species_id=_python(seeded_session).id,
    )
    elsewhere = Enclosure(name="T8", kind=EnclosureKind.TERRARIUM)
    seeded_session.add_all([place, elsewhere])
    seeded_session.flush()
    housed = _animal(seeded_session, "PR-0102", enclosure_id=elsewhere.id)
    new = _animal(seeded_session, "PR-0101")
    _animal(seeded_session, "PR-0103", status=AnimalStatus.SOLD)
    living_here = _animal(seeded_session, "PR-0104", enclosure_id=place.id)

    rows = place_assign.candidates(seeded_session, place)
    uids = [row.animal.uid for row in rows]

    assert uids[:2] == [new.uid, housed.uid]
    assert [row.group for row in rows[:2]] == ["unplaced", "species"]
    assert "PR-0103" not in uids
    assert living_here.uid not in uids
    assert rows[1].current is not None
    assert rows[1].current.name == "T8"


def test_assigning_moves_the_animal_and_writes_it_down(seeded_session: Session) -> None:
    place = Enclosure(name="T7", kind=EnclosureKind.TERRARIUM)
    seeded_session.add(place)
    seeded_session.flush()
    animal = _animal(seeded_session, "PR-0110")

    outcome = place_assign.assign(
        seeded_session, animal, place, reason=PlacementReason.ARRIVAL, note="from Hamm"
    )

    assert outcome == place_assign.PLACED
    assert animal.enclosure_id == place.id
    record = seeded_session.scalar(select(Placement).where(Placement.animal_id == animal.id))
    assert record is not None
    assert (record.reason, record.note) == (PlacementReason.ARRIVAL, "from Hamm")
    assert place_assign.assign(seeded_session, animal, place) == place_assign.SAME
    assert place_assign.reason_of("death") is PlacementReason.MOVE


def test_a_rack_is_filled_box_by_box(seeded_session: Session) -> None:
    rack, boxes = _rack(seeded_session)
    _other_rack, other_boxes = _rack(seeded_session, "XX")
    first = _animal(seeded_session, "PR-0120")
    second = _animal(seeded_session, "PR-0121")
    form = FormData(
        {
            f"box_{boxes[0].id}": str(first.id),
            f"box_{boxes[1].id}": str(first.id),
            f"box_{boxes[2].id}": "",
            f"box_{other_boxes[0].id}": str(second.id),
        }
    )

    result = place_assign.assign_rack(seeded_session, rack.id, form)

    assert [(animal.uid, box.name) for animal, box in result.placed] == [("PR-0120", "LP-1")]
    assert [animal.uid for animal in result.twice] == ["PR-0120"]
    assert second.enclosure_id is None


def test_placing_from_the_box_and_the_rack_on_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            rack, boxes = _rack(session, "R5")
            one = _animal(session, "PR-0130")
            two = _animal(session, "PR-0131")
            rack_id, box_ids = rack.id, [box.id for box in boxes]
            one_id, two_id = one.id, two.id
        box_page = client.get(f"/housing/enclosures/{box_ids[0]}").text
        token = client.cookies[CSRF_COOKIE]
        placed = client.post(
            f"/housing/enclosures/{box_ids[0]}/assign",
            data={"csrf_token": token, "animal_id": str(one_id), "reason": "arrival"},
        )
        rack_page = client.get(f"/housing/racks/{rack_id}").text
        filled = client.post(
            f"/housing/racks/{rack_id}/assign",
            data={"csrf_token": token, f"box_{box_ids[1]}": str(two_id), "reason": "move"},
        )
        with session_scope() as session:
            assert session.get(Animal, one_id).enclosure_id == box_ids[0]  # type: ignore[union-attr]
            assert session.get(Animal, two_id).enclosure_id == box_ids[1]  # type: ignore[union-attr]
        refused = client.post(
            f"/housing/enclosures/{box_ids[2]}/assign",
            data={"csrf_token": token, "animal_id": "999999"},
        )

    assert "Put an animal here" in box_page
    assert "PR-0130" in box_page
    assert placed.status_code == HTTPStatus.OK
    assert "now lives here" in placed.text
    assert "Put animals into the boxes" in rack_page
    assert "1 animal put into its box." in filled.text
    assert "Pick an animal from the list." in refused.text
