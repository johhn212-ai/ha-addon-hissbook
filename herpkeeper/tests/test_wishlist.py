"""Plans: kept apart from the animals, checked against the partner, made real."""

from __future__ import annotations

import json
from http import HTTPStatus

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import overview, wishlist
from app.breeding import create_pairing
from app.db import session_scope
from app.enums import (
    AnimalStatus,
    EnclosureKind,
    Origin,
    Sex,
    WishKind,
    WishStatus,
    Zygosity,
)
from app.forms import GeneEntry
from app.ingress import CSRF_COOKIE
from app.models import (
    Animal,
    AnimalGene,
    Enclosure,
    Gene,
    Species,
    WishlistItem,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _python(session: Session) -> Species:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species


def _gene(session: Session, name: str) -> Gene:
    gene = session.scalar(
        select(Gene).where(Gene.name == name, Gene.species_id == _python(session).id)
    )
    assert gene is not None, name
    return gene


def _animal(
    session: Session, uid: str, sex: Sex, genes: tuple[tuple[str, Zygosity], ...] = ()
) -> Animal:
    animal = Animal(uid=uid, species_id=_python(session).id, sex=sex, status=AnimalStatus.BREEDING)
    session.add(animal)
    session.flush()
    for name, zygosity in genes:
        session.add(
            AnimalGene(animal_id=animal.id, gene_id=_gene(session, name).id, zygosity=zygosity)
        )
    session.flush()
    return animal


def _plan(session: Session, **values: object) -> WishlistItem:
    form = wishlist.WishForm(**values)  # type: ignore[arg-type]
    wishlist.validate(session, form)
    assert form.valid, form.errors
    return wishlist.save(session, form)


def test_a_plan_is_not_an_animal(seeded_session: Session) -> None:
    before = seeded_session.scalar(select(func.count(Animal.id)))
    _plan(
        seeded_session,
        kind=WishKind.PURCHASE,
        title="Black Pastel Clown",
        species_id=_python(seeded_session).id,
        sex=Sex.FEMALE,
        season_target="2027/28",
    )
    assert seeded_session.scalar(select(func.count(Animal.id))) == before
    assert overview.build(seeded_session).animals == before


def test_genes_are_checked_as_an_animals_are(seeded_session: Session) -> None:
    clown = _gene(seeded_session, "Clown")
    form = wishlist.WishForm(
        kind=WishKind.HOLDBACK,
        title="HB",
        species_id=_python(seeded_session).id,
        genes=[GeneEntry(gene_id=clown.id, zygosity=Zygosity.POSSIBLE_HET)],
    )
    wishlist.validate(seeded_session, form)
    assert "probability.0" in form.errors

    form = wishlist.WishForm(
        kind=WishKind.HOLDBACK,
        title="HB",
        species_id=_python(seeded_session).id,
        genes=[GeneEntry(gene_id=clown.id, zygosity=Zygosity.SINGLE)],
    )
    wishlist.validate(seeded_session, form)
    assert "zygosity.0" in form.errors


def test_black_pastel_to_black_pastel_is_flagged(seeded_session: Session) -> None:
    male = _animal(seeded_session, "PR-0908", Sex.MALE, (("Black Pastel", Zygosity.SINGLE),))
    plan = _plan(
        seeded_session,
        kind=WishKind.PURCHASE,
        title="Black Pastel female",
        species_id=_python(seeded_session).id,
        sex=Sex.FEMALE,
        pair_with_id=male.id,
        genes=[
            GeneEntry(gene_id=_gene(seeded_session, "Black Pastel").id, zygosity=Zygosity.SINGLE)
        ],
    )

    checks = wishlist.genetics_check(seeded_session, plan)

    assert checks
    assert any(round(share.percent) == 25 for share in checks)


def test_a_holdback_becomes_an_animal_with_its_parents(seeded_session: Session) -> None:
    male = _animal(seeded_session, "PR-0908", Sex.MALE)
    female = _animal(seeded_session, "PR-0907", Sex.FEMALE)
    pairing = create_pairing(seeded_session, male, female, "2026/27")
    plan = _plan(
        seeded_session,
        kind=WishKind.HOLDBACK,
        status=WishStatus.PLANNED,
        title="HB-01",
        species_id=_python(seeded_session).id,
        sex=Sex.FEMALE,
        pairing_ids=[pairing.id],
        genes=[GeneEntry(gene_id=_gene(seeded_session, "Clown").id, zygosity=Zygosity.VISUAL)],
    )
    assert wishlist.holdbacks_for(seeded_session, pairing.id) == [plan]

    animal = wishlist.fulfil(seeded_session, plan)

    assert (animal.sire_id, animal.dam_id) == (male.id, female.id)
    assert animal.origin is Origin.OWN
    assert animal.sex is Sex.FEMALE
    assert plan.status is WishStatus.DONE
    assert plan.result_animal_id == animal.id
    carried = seeded_session.scalars(select(AnimalGene).where(AnimalGene.animal_id == animal.id))
    assert [(row.gene_id, row.zygosity) for row in carried] == [
        (_gene(seeded_session, "Clown").id, Zygosity.VISUAL)
    ]


def test_the_season_says_when_the_plans_will_not_fit(seeded_session: Session) -> None:
    for name in ("A", "B"):
        seeded_session.add(Enclosure(name=f"cap-{name}", kind=EnclosureKind.TERRARIUM))
    seeded_session.flush()
    _animal(seeded_session, "PR-0950", Sex.MALE)
    start = wishlist.capacity(seeded_session, "2027/28")
    for index in range(start.places - start.adults + 1):
        _plan(
            seeded_session,
            kind=WishKind.PURCHASE,
            status=WishStatus.PLANNED,
            title=f"buy {index}",
            season_target="2027/28",
        )
    _plan(seeded_session, kind=WishKind.EQUIPMENT, title="box", season_target="2027/28")

    full = wishlist.capacity(seeded_session, "2027/28")

    assert full.over
    assert full.planned == start.places - start.adults + 1
    assert not wishlist.capacity(seeded_session, "2028/29").over or start.places < start.adults


def test_a_plan_file_is_added_whole_or_not_at_all(seeded_session: Session) -> None:
    male = _animal(seeded_session, "PR-0908", Sex.MALE)
    female = _animal(seeded_session, "PR-0907", Sex.FEMALE)
    create_pairing(seeded_session, male, female, "2026/27")
    good = {
        "plans": [
            {
                "kind": "holdback",
                "status": "planned",
                "species": "python_regius",
                "sex": "F",
                "season_target": "2026/27",
                "title": "HB-01",
                "pairings": [["PR-0908", "PR-0907", "2026/27"]],
                "genes": [
                    {"gene": "clown", "zygosity": "visual"},
                    {"gene": "Desert Ghost", "zygosity": "poss_het", "probability": 50},
                ],
            },
            {"kind": "equipment", "status": "planned", "title": "KARANTENA-2"},
        ]
    }
    assert wishlist.import_plans(seeded_session, good) == 2
    broken = {"plans": [{"kind": "purchase", "title": "X", "pair_with": "PR-9999"}]}
    with pytest.raises(wishlist.PlanFileError) as refused:
        wishlist.import_plans(seeded_session, broken)
    assert "PR-9999" in str(refused.value)


def test_the_screens_list_edit_and_import(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            species_id = _python(session).id
        page = client.get("/wishlist")
        assert page.status_code == HTTPStatus.OK
        assert "Capacity in" in page.text
        token = client.cookies[CSRF_COOKIE]
        created = client.post(
            "/wishlist",
            data={
                "csrf_token": token,
                "title": "DG het Clown male",
                "kind": "purchase",
                "status": "idea",
                "species_id": str(species_id),
                "sex": "M",
                "season_target": "2027/28",
                "morph_options": "Pied DH DG Clown\nDG het Clown",
                "price": "600",
                "currency": "EUR",
                "gene_id": "",
            },
            follow_redirects=False,
        )
        assert created.status_code == HTTPStatus.SEE_OTHER
        detail = client.get(created.headers["location"]).text
        refused = client.post(
            "/wishlist",
            data={"csrf_token": token, "title": "", "season_target": "27/28"},
        )
        imported = client.post(
            "/wishlist/import",
            data={"csrf_token": token},
            files={
                "file": (
                    "plans.json",
                    json.dumps({"plans": [{"kind": "equipment", "title": "SAMLA lids"}]}),
                    "application/json",
                )
            },
            follow_redirects=False,
        )
        listed = client.get(imported.headers["location"]).text

    assert "Pied DH DG Clown" in detail
    assert "Fulfil: create the animal" in detail
    assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "A season is written like 2027/28." in refused.text
    assert "1 plan added." in listed
    assert "SAMLA lids" in listed
    assert "DG het Clown male" in listed


def test_only_places_meant_for_adults_count_once_any_is_marked(
    seeded_session: Session,
) -> None:
    from app import places
    from app.models import Rack

    rack = Rack(name="LP", shelf_count=3)
    seeded_session.add(rack)
    seeded_session.flush()
    for shelf in (1, 2, 3):
        seeded_session.add(
            Enclosure(
                name=f"LP-{shelf}",
                kind=EnclosureKind.RACK_BOX,
                rack_id=rack.id,
                shelf=shelf,
                column=1,
            )
        )
    adult = Enclosure(name="T-big", kind=EnclosureKind.TERRARIUM)
    seeded_session.add(adult)
    seeded_session.flush()
    unmarked = wishlist.capacity(seeded_session, "2027/28")
    assert not unmarked.marked
    assert unmarked.places >= 4

    assert places.mark_rack(seeded_session, rack.id, "young") == 3
    adult.intended_for = "adult"
    seeded_session.flush()
    marked = wishlist.capacity(seeded_session, "2027/28")

    assert marked.marked
    assert marked.places == 1
    assert places.intended("nonsense") is None


def test_a_rack_is_marked_from_its_page(build_client: ClientFactory) -> None:
    from app.models import Rack, RackColumn

    with build_client(ENGLISH) as client:
        with session_scope() as session:
            rack = Rack(name="R9", shelf_count=2)
            session.add(rack)
            session.flush()
            session.add(RackColumn(rack_id=rack.id, index=1, width_mm=400))
            for shelf in (1, 2):
                session.add(
                    Enclosure(
                        name=f"R9-{shelf}",
                        kind=EnclosureKind.RACK_BOX,
                        rack_id=rack.id,
                        shelf=shelf,
                        column=1,
                    )
                )
            rack_id = rack.id
        page = client.get(f"/housing/racks/{rack_id}").text
        assert "Every box of this rack is meant for" in page
        client.post(
            f"/housing/racks/{rack_id}/intended",
            data={"csrf_token": client.cookies[CSRF_COOKIE], "intended_for": "adult"},
        )
        plans = client.get("/wishlist").text

    assert "2 places meant for adults" in plans
