"""Offering, reserving and selling an animal, its advert and its certificate."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from http import HTTPStatus
from pathlib import Path

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import certificate, events, pedigree, placement, sales
from app.db import session_scope
from app.enums import (
    AnimalStatus,
    EnclosureKind,
    EventType,
    HatchPrecision,
    PlacementReason,
    Sex,
)
from app.i18n import load_catalogues, set_language
from app.ingress import CSRF_COOKIE
from app.models import Animal, Enclosure, Placement, Sale, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
FONTS = pytest.mark.skipif(
    not certificate.fonts_available(), reason="DejaVu Sans is not installed here"
)


def _species(session: Session) -> Species:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species


def _animal(session: Session, **values: object) -> Animal:
    fields: dict[str, object] = {
        "uid": "SL-0001",
        "name": "Luna",
        "species_id": _species(session).id,
        "sex": Sex.FEMALE,
        "status": AnimalStatus.HOLDBACK,
        "hatch_date": date(2025, 6, 14),
        "hatch_precision": HatchPrecision.DAY,
    }
    fields.update(values)
    animal = Animal(**fields)
    session.add(animal)
    session.flush()
    return animal


def _feed(session: Session, animal: Animal, *, taken: bool, days_ago: int) -> None:
    payload: dict[str, object] = {"accepted": taken}
    if taken:
        payload.update({"food_group": "rodent", "count": 1, "prey_state": "frozen_thawed"})
    events.record(
        session,
        EventType.FEED,
        animal=animal,
        payload=payload,
        ts=datetime.now(UTC) - timedelta(days=days_ago),
    )


@pytest.mark.parametrize(
    ("typed", "amount"),
    [
        ("2500", Decimal("2500.00")),
        ("2 500,50", Decimal("2500.50")),
        ("2\u00a0500,5", Decimal("2500.50")),
        ("0", Decimal("0.00")),
        ("", None),
    ],
)
def test_an_amount_is_read_as_typed(typed: str, amount: Decimal | None) -> None:
    assert sales.parse_amount(typed) == amount


@pytest.mark.parametrize("typed", ["abc", "-1", "12.345", "NaN", "20000000"])
def test_an_amount_that_is_not_one_is_refused(typed: str) -> None:
    with pytest.raises(sales.SaleError) as raised:
        sales.parse_amount(typed)

    assert raised.value.reason == sales.REASON_AMOUNT


def test_offering_puts_the_animal_up_for_sale(seeded_session: Session) -> None:
    animal = _animal(seeded_session)

    sale = sales.offer(
        seeded_session, animal, {"asking_price": "3500", "channel": "expo", "channel_note": "Praha"}
    )

    assert animal.status is AnimalStatus.FOR_SALE
    assert sale.asking_price == Decimal("3500.00")
    assert sale.channel_note == "Praha"


def test_a_second_offer_changes_the_first(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})

    sales.offer(seeded_session, animal, {"asking_price": "3000"})

    assert len(list(seeded_session.scalars(select(Sale)))) == 1
    sale = sales.sale_of(seeded_session, animal)
    assert sale is not None
    assert sale.asking_price == Decimal("3000.00")


def test_a_sold_animal_is_not_offered_again(seeded_session: Session) -> None:
    animal = _animal(seeded_session, status=AnimalStatus.SOLD)

    with pytest.raises(sales.SaleError) as raised:
        sales.offer(seeded_session, animal, {"asking_price": "100"})

    assert raised.value.reason == sales.REASON_STATE


def test_taking_an_animal_off_sale_keeps_it(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})

    sales.withdraw(seeded_session, animal)

    assert animal.status is AnimalStatus.HOLDBACK
    assert sales.sale_of(seeded_session, animal) is None


def test_a_reservation_needs_a_buyer(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})

    with pytest.raises(sales.SaleError) as raised:
        sales.reserve(seeded_session, animal, {"buyer_name": "  "})

    assert raised.value.reason == sales.REASON_BUYER


def test_a_deposit_above_the_price_is_refused(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})

    with pytest.raises(sales.SaleError) as raised:
        sales.reserve(seeded_session, animal, {"buyer_name": "Kupec A", "deposit": "4000"})

    assert raised.value.reason == sales.REASON_DEPOSIT


def test_a_reservation_holds_the_animal_and_can_be_let_go(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})

    sale = sales.reserve(
        seeded_session,
        animal,
        {"buyer_name": "Kupec A", "buyer_contact": "kupec@example.invalid", "deposit": "500"},
    )
    assert animal.status is AnimalStatus.RESERVED
    assert sale.deposit == Decimal("500.00")
    assert sale.reserved_at is not None

    sales.release(seeded_session, animal)

    assert animal.status is AnimalStatus.FOR_SALE
    assert (sale.buyer_name, sale.buyer_contact, sale.deposit, sale.reserved_at) == (
        None,
        None,
        None,
        None,
    )


def test_selling_closes_the_sale_and_empties_the_place(seeded_session: Session) -> None:
    place = Enclosure(name="SL-BOX", kind=EnclosureKind.TERRARIUM)
    seeded_session.add(place)
    seeded_session.flush()
    animal = _animal(seeded_session, enclosure_id=place.id)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})
    sales.reserve(seeded_session, animal, {"buyer_name": "Kupec A", "deposit": "500"})

    sale = sales.sell(seeded_session, animal, {"price": "", "sold_on": ""})

    assert animal.status is AnimalStatus.SOLD
    assert animal.enclosure_id is None
    assert sale.price == Decimal("3500.00")
    assert sale.sold_at is not None
    assert sale.sold_at <= datetime.now(UTC)
    moved = seeded_session.scalar(select(Placement).where(Placement.animal_id == animal.id))
    assert moved is not None
    assert moved.reason is PlacementReason.SALE
    assert moved.enclosure_id is None


def test_a_sale_can_be_closed_without_a_reservation(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {})

    sale = sales.sell(
        seeded_session, animal, {"price": "2800", "sold_on": "2026-09-01", "buyer_name": "B"}
    )

    assert sale.price == Decimal("2800.00")
    assert sale.buyer_name == "B"
    assert sale.sold_at is not None
    assert sale.sold_at.date() == date(2026, 9, 1)


def test_a_sale_without_any_price_is_refused(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {})

    with pytest.raises(sales.SaleError) as raised:
        sales.sell(seeded_session, animal, {"price": ""})

    assert raised.value.reason == sales.REASON_AMOUNT


def test_a_sale_in_the_future_is_refused(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "100"})
    tomorrow = (sales.local_today() + timedelta(days=1)).isoformat()

    with pytest.raises(sales.SaleError) as raised:
        sales.sell(seeded_session, animal, {"sold_on": tomorrow})

    assert raised.value.reason == sales.REASON_DATE


def test_the_buyer_is_forgotten_and_the_price_kept(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})
    sales.reserve(seeded_session, animal, {"buyer_name": "Kupec A", "buyer_contact": "123"})
    sales.sell(seeded_session, animal, {})

    sale = sales.anonymise(seeded_session, animal)

    assert (sale.buyer_name, sale.buyer_contact) == (None, None)
    assert sale.price == Decimal("3500.00")


def test_an_unsold_buyer_is_not_forgotten_by_the_wrong_button(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3500"})
    sales.reserve(seeded_session, animal, {"buyer_name": "Kupec A"})

    with pytest.raises(sales.SaleError):
        sales.anonymise(seeded_session, animal)


def test_a_new_offer_starts_clean_after_an_earlier_reservation(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    sales.offer(seeded_session, animal, {"asking_price": "3000"})
    sales.reserve(seeded_session, animal, {"buyer_name": "Old Buyer", "deposit": "1000"})
    animal.status = AnimalStatus.HOLDBACK  # changed on the edit form

    sale = sales.offer(seeded_session, animal, {"asking_price": "800"})
    assert (sale.buyer_name, sale.buyer_contact, sale.deposit, sale.reserved_at) == (
        None,
        None,
        None,
        None,
    )
    sold = sales.sell(seeded_session, animal, {"price": "800"})

    assert sold.price == Decimal("800.00")


def test_an_animal_marked_reserved_without_a_sale_can_be_offered(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session, status=AnimalStatus.RESERVED)

    sale = sales.offer(seeded_session, animal, {"asking_price": "900"})

    assert animal.status is AnimalStatus.FOR_SALE
    assert sale.asking_price == Decimal("900.00")


def test_a_sale_before_the_last_move_is_refused(seeded_session: Session) -> None:
    place = Enclosure(name="SL-MOVE", kind=EnclosureKind.TERRARIUM)
    seeded_session.add(place)
    seeded_session.flush()
    animal = _animal(seeded_session)
    placement.move(seeded_session, animal, place, at=datetime.now(UTC) - timedelta(days=2))
    sales.offer(seeded_session, animal, {"asking_price": "100"})
    too_early = (sales.local_today() - timedelta(days=5)).isoformat()

    with pytest.raises(sales.SaleError) as raised:
        sales.sell(seeded_session, animal, {"sold_on": too_early})

    assert raised.value.reason == sales.REASON_BEFORE_MOVE


def test_a_sale_today_is_never_in_the_future_nor_before_the_move(seeded_session: Session) -> None:
    place = Enclosure(name="SL-TODAY", kind=EnclosureKind.TERRARIUM)
    seeded_session.add(place)
    seeded_session.flush()
    animal = _animal(seeded_session)
    moved = placement.move(seeded_session, animal, place, at=datetime.now(UTC))
    sales.offer(seeded_session, animal, {"asking_price": "100"})

    sale = sales.sell(seeded_session, animal, {})

    assert sale.sold_at is not None
    assert moved.moved_at < sale.sold_at <= datetime.now(UTC) + timedelta(seconds=2)


def test_an_unknown_hatch_date_is_left_out_of_the_advert(seeded_session: Session) -> None:
    animal = _animal(seeded_session, hatch_precision=HatchPrecision.UNKNOWN)
    sale = sales.offer(seeded_session, animal, {"asking_price": "100"})

    set_language("en")
    text = sales.advert(seeded_session, animal, _species(seeded_session), "Normal", sale)

    assert "hatched" not in text
    assert "2025" not in text


def test_the_feeding_record_counts_the_latest_feeds(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    for days_ago, taken in ((40, True), (30, False), (20, True), (10, True)):
        _feed(seeded_session, animal, taken=taken, days_ago=days_ago)

    record = sales.feeding_record(seeded_session, animal)

    assert (record.offered, record.taken) == (4, 3)
    assert record.prey_state == "frozen_thawed"
    assert record.last_taken is not None


def test_the_advert_says_what_a_buyer_asks(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    _feed(seeded_session, animal, taken=True, days_ago=6)
    _feed(seeded_session, animal, taken=False, days_ago=3)
    events.record(seeded_session, EventType.WEIGHT, animal=animal, payload={"grams": 412})
    sale = sales.offer(seeded_session, animal, {"asking_price": "3500"})

    set_language("en")
    try:
        text = sales.advert(seeded_session, animal, _species(seeded_session), "Pastel", sale)
    finally:
        set_language("en")

    assert "Python regius" in text
    assert "Pastel" in text
    assert "Female" in text
    assert "June 14, 2025" in text
    assert "412 g" in text
    assert "1 of the last 2 feeds taken" in text
    assert "3,500.00" in text
    assert "CZK" in text
    assert "SL-0001" in text


def test_the_advert_is_written_in_czech(seeded_session: Session) -> None:
    animal = _animal(seeded_session, hatch_precision=HatchPrecision.YEAR)
    sale = sales.offer(seeded_session, animal, {"asking_price": "3500"})
    load_catalogues()

    set_language("cs")
    try:
        text = sales.advert(seeded_session, animal, _species(seeded_session), "Pastel", sale)
    finally:
        set_language("en")

    assert "Samice" in text
    assert "2025" in text
    assert "Kč" in text
    assert "Cena" in text


def _data(session: Session, animal: Animal) -> certificate.CertificateData:
    return certificate.CertificateData(
        animal=animal,
        species=_species(session),
        morph="Pastel",
        carried=[],
        lineage=pedigree.of(session, animal),
        breeder="Chov U Lesa",
        issued=date(2026, 9, 29),
    )


@FONTS
def test_the_certificate_is_a_pdf(seeded_session: Session) -> None:
    animal = _animal(seeded_session)

    set_language("cs")
    try:
        document = certificate.render(_data(seeded_session, animal))
    finally:
        set_language("en")

    assert document.startswith(b"%PDF-")
    assert len(document) > 2000


def test_without_its_typeface_the_certificate_says_so(
    seeded_session: Session, tmp_path: Path
) -> None:
    animal = _animal(seeded_session)

    with pytest.raises(certificate.CertificateError):
        certificate.render(_data(seeded_session, animal), folder=tmp_path)


def _token(client: httpx2.Client, animal_id: int) -> str:
    client.get(f"/animals/{animal_id}")
    return client.cookies[CSRF_COOKIE]


def _stored_animal() -> int:
    with session_scope() as session:
        return _animal(session).id


def test_the_card_offers_the_animal_for_sale(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id = _stored_animal()
        page = client.get(f"/animals/{animal_id}")

    assert f"/animals/{animal_id}/sale/offer" in page.text
    assert "Offer for sale" in page.text


def test_a_sale_goes_from_offer_to_forgotten_buyer_on_the_card(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id = _stored_animal()
        base = f"/animals/{animal_id}/sale"
        token = _token(client, animal_id)
        offered = client.post(
            f"{base}/offer",
            data={"csrf_token": token, "asking_price": "3500", "channel": "expo"},
            follow_redirects=False,
        )
        page = client.get(f"/animals/{animal_id}")
        client.post(
            f"{base}/reserve",
            data={"csrf_token": token, "buyer_name": "Kupec A", "deposit": "500"},
        )
        client.post(f"{base}/sell", data={"csrf_token": token, "price": "3400"})
        sold = client.get(f"/animals/{animal_id}")
        client.post(f"{base}/anonymise", data={"csrf_token": token})
        forgotten = client.get(f"/animals/{animal_id}")

    assert offered.status_code == HTTPStatus.SEE_OTHER
    assert offered.headers["location"].endswith("#sale")
    assert 'class="field advert"' in page.text
    assert "3,500.00" in page.text
    assert "Kupec A" in sold.text
    assert "3,400.00" in sold.text
    assert "Kupec A" not in forgotten.text
    with session_scope() as session:
        animal = session.get(Animal, animal_id)
        assert animal is not None
        assert animal.status is AnimalStatus.SOLD


def test_forgetting_the_buyer_asks_first_in_any_language(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal = _animal(session)
            sales.offer(session, animal, {"asking_price": "100"})
            sales.reserve(session, animal, {"buyer_name": "Kupec A"})
            sales.sell(session, animal, {})
            animal_id = animal.id
        page = client.get(f"/animals/{animal_id}")

    # The apostrophe of "buyer's" is escaped, so the dialog's script compiles.
    assert 'return confirm("Forget the buyer\\u0027s name' in page.text


def test_a_card_marked_for_sale_without_a_sale_offers_one(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session, status=AnimalStatus.FOR_SALE).id
        page = client.get(f"/animals/{animal_id}")

    assert f"/animals/{animal_id}/sale/offer" in page.text
    assert "Offer for sale" in page.text


def test_a_wrong_amount_is_named_on_the_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id = _stored_animal()
        response = client.post(
            f"/animals/{animal_id}/sale/offer",
            data={"csrf_token": _token(client, animal_id), "asking_price": "tři tisíce"},
        )

    assert "An amount is a number with at most two decimals" in response.text
    with session_scope() as session:
        animal = session.get(Animal, animal_id)
        assert animal is not None
        assert animal.status is AnimalStatus.HOLDBACK


@FONTS
def test_the_certificate_is_served_as_a_pdf(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        animal_id = _stored_animal()
        response = client.get(f"/animals/{animal_id}/sale/certificate.pdf")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/pdf"
    assert "SL-0001-certificate.pdf" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-")


def test_a_sale_step_for_an_unknown_animal_is_not_found(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        client.get("/animals")
        response = client.post(
            "/animals/99999/sale/offer",
            data={"csrf_token": client.cookies[CSRF_COOKIE]},
        )

    assert response.status_code == HTTPStatus.NOT_FOUND
