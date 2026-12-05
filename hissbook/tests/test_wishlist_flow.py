"""A plan's life: the log, offers, closing, coming true with money and quarantine, the board."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from http import HTTPStatus
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from app import media, reminders, wishlist
from app import wishlist_flow as flow
from app.db import session_scope
from app.enums import (
    ExpenseCategory,
    Sex,
    WishKind,
    WishNoteKind,
    WishOfferStatus,
    WishPriority,
    WishStatus,
)
from app.ingress import CSRF_COOKIE
from app.models import (
    Animal,
    Expense,
    Quarantine,
    Species,
    WishlistItem,
    WishlistNote,
    WishlistOffer,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
TODAY = date(2026, 11, 30)


def _python(session: Session) -> Species:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species


def _plan(session: Session, **values: object) -> WishlistItem:
    form = wishlist.WishForm(**values)  # type: ignore[arg-type]
    wishlist.validate(session, form)
    assert form.valid, form.errors
    return wishlist.save(session, form)


def _purchase(session: Session, **values: object) -> WishlistItem:
    defaults: dict[str, object] = {
        "kind": WishKind.PURCHASE,
        "status": WishStatus.IDEA,
        "title": "Clown het DG female",
        "species_id": _python(session).id,
        "sex": Sex.FEMALE,
        "season_target": "2027/28",
    }
    defaults.update(values)
    return _plan(session, **defaults)


def _offer(session: Session, item: WishlistItem, **values: str) -> WishlistOffer:
    data = {"title": "Clown het DG 2024", "price": "450", "currency": "EUR", **values}
    form = flow.parse_offer(FormData(data))
    assert not form.errors, form.errors
    return flow.add_offer(session, item, form)


def test_the_log_keeps_typed_lines_and_the_moves(seeded_session: Session) -> None:
    item = _purchase(seeded_session)
    flow.add_note(seeded_session, item, "contact", "Wrote to the seller")
    flow.add_note(seeded_session, item, "status", "typed as a move")  # not allowed: a note
    flow.set_status(seeded_session, item, "planned")

    notes = flow.notes_of(seeded_session, item.id)
    kinds = [note.kind for note in notes]

    assert WishNoteKind.CONTACT in kinds
    assert kinds.count(WishNoteKind.STATUS) == 1
    assert any("Idea" in note.body and "Planned" in note.body for note in notes)
    with pytest.raises(flow.FlowError):
        flow.add_note(seeded_session, item, "note", "   ")
    move = next(note for note in notes if note.kind is WishNoteKind.STATUS)
    with pytest.raises(flow.FlowError):
        flow.remove_note(seeded_session, move)


def test_dropping_asks_for_a_reason_and_a_closed_plan_waits(seeded_session: Session) -> None:
    item = _purchase(seeded_session)
    with pytest.raises(flow.FlowError):
        flow.close(seeded_session, item, WishStatus.DROPPED, "", TODAY)
    flow.close(seeded_session, item, WishStatus.DROPPED, "Bought elsewhere", TODAY)

    assert item.status is WishStatus.DROPPED
    assert item.closed_on == TODAY
    assert item.close_reason == "Bought elsewhere"
    with pytest.raises(flow.FlowError):
        flow.postpone(seeded_session, item, TODAY)
    with pytest.raises(flow.FlowError):
        flow.add_offer(seeded_session, item, flow.parse_offer(FormData({"title": "x"})))
    flow.reopen(seeded_session, item)
    assert item.status is WishStatus.PLANNED
    assert item.closed_on is None


def test_postponing_moves_to_the_next_season(seeded_session: Session) -> None:
    item = _purchase(seeded_session, season_target="2027/28")
    assert flow.postpone(seeded_session, item, TODAY) == "2028/29"
    undated = _purchase(seeded_session, season_target=None, title="Some day")
    assert flow.postpone(seeded_session, undated, TODAY) == "2027/28"
    assert flow.next_season(None, date(2026, 3, 1)) == "2026/27"


def test_choosing_an_offer_carries_its_price_and_plans_it(seeded_session: Session) -> None:
    item = _purchase(seeded_session)
    cheap = _offer(seeded_session, item, title="A", price="300")
    dear = _offer(seeded_session, item, title="B", price="900", seller="Breeder X")
    flow.choose_offer(seeded_session, item, cheap)
    flow.choose_offer(seeded_session, item, dear)
    flow.reject_offer(seeded_session, cheap, "Too small")

    assert item.status is WishStatus.PLANNED
    assert item.chosen_offer_id == dear.id
    assert (item.price, item.currency) == (Decimal("900.00"), "EUR")
    assert dear.status is WishOfferStatus.CHOSEN
    assert cheap.status is WishOfferStatus.REJECTED
    assert cheap.reason == "Too small"
    assert [offer.id for offer in flow.offers_of(seeded_session, item.id)] == [dear.id, cheap.id]
    with pytest.raises(flow.FlowError):
        flow.reject_offer(seeded_session, dear, "")


def test_an_offer_link_must_be_a_web_address() -> None:
    form = flow.parse_offer(FormData({"title": "x", "url": "javascript:alert(1)"}))
    assert "url" in form.errors
    priced = flow.parse_offer(FormData({"title": "x", "price": "12,5"}))
    assert (priced.price, priced.currency) == (Decimal("12.50"), "CZK")


def test_coming_true_writes_the_animal_the_expense_and_the_quarantine(
    seeded_session: Session,
) -> None:
    item = _purchase(seeded_session, price=Decimal("15000"), currency="CZK")
    offer = _offer(seeded_session, item, title="Female", price="15000", currency="CZK", seller="X")
    flow.choose_offer(seeded_session, item, offer)
    confirmed = flow.parse_fulfilment(
        FormData({"paid_czk": "14 500", "quarantine": "1", "quarantine_days": "45"}), item
    )
    animal = flow.fulfil(seeded_session, item, confirmed, TODAY)

    assert animal is not None
    assert animal.purchase_price == Decimal("14500.00")
    assert animal.breeder == "X"
    assert item.status is WishStatus.DONE
    assert item.closed_on == TODAY
    expense = seeded_session.get(Expense, item.expense_id)
    assert expense is not None
    assert (expense.amount, expense.category) == (Decimal("14500.00"), ExpenseCategory.ANIMALS)
    stretch = seeded_session.scalar(select(Quarantine).where(Quarantine.animal_id == animal.id))
    assert stretch is not None
    assert stretch.planned_days == 45
    with pytest.raises(flow.FlowError):
        flow.fulfil(seeded_session, item, confirmed, TODAY)


def test_equipment_comes_true_with_an_expense_and_no_animal(seeded_session: Session) -> None:
    before = seeded_session.scalar(select(func.count(Animal.id)))
    item = _plan(seeded_session, kind=WishKind.EQUIPMENT, title="Rack lids", budget_czk=None)
    result = flow.fulfil(seeded_session, item, flow.Fulfilment(paid_czk=Decimal(800)), TODAY)

    assert result is None
    assert seeded_session.scalar(select(func.count(Animal.id))) == before
    expense = seeded_session.get(Expense, item.expense_id)
    assert expense is not None
    assert expense.category is ExpenseCategory.EQUIPMENT


def test_quarantine_days_are_checked(seeded_session: Session) -> None:
    item = _purchase(seeded_session)
    with pytest.raises(flow.FlowError):
        flow.parse_fulfilment(FormData({"quarantine": "1", "quarantine_days": "0"}), item)
    without = flow.parse_fulfilment(FormData({"paid_czk": ""}), item)
    assert without == flow.Fulfilment()


def test_a_passed_over_candidate_moves_under_its_plan(seeded_session: Session) -> None:
    target = _purchase(seeded_session, title="Second DG male", sex=Sex.MALE)
    candidate = _plan(
        seeded_session,
        kind=WishKind.REJECTED_CANDIDATE,
        title="GHI DG het Clown",
        species_id=_python(seeded_session).id,
        sex=Sex.MALE,
        price=Decimal(650),
        currency="EUR",
        reason="Too expensive",
    )
    flow.log(seeded_session, candidate, "old line")
    candidate.status = WishStatus.DROPPED
    archive = dict(flow.board(seeded_session, flow.BoardFilters(tab="archive"), TODAY).groups)
    assert [card.item.id for card in archive["candidates"]] == [candidate.id]
    assert flow.adoptable_targets(seeded_session, candidate)[0].id == target.id
    offer = flow.adopt(seeded_session, candidate, target)

    assert offer.item_id == target.id
    assert offer.status is WishOfferStatus.REJECTED
    assert offer.reason == "Too expensive"
    assert (offer.price, offer.currency) == (Decimal("650.00"), "EUR")
    assert seeded_session.get(WishlistItem, candidate.id) is None
    bodies = [note.body for note in flow.notes_of(seeded_session, target.id)]
    assert "old line" in bodies


def test_only_a_closed_plan_can_be_removed(seeded_session: Session) -> None:
    item = _purchase(seeded_session)
    _offer(seeded_session, item)
    with pytest.raises(flow.FlowError):
        flow.remove(seeded_session, item)
    flow.close(seeded_session, item, WishStatus.DROPPED, "No", TODAY)
    item_id = item.id
    flow.remove(seeded_session, item)

    assert seeded_session.get(WishlistItem, item_id) is None
    assert not seeded_session.scalars(
        select(WishlistNote).where(WishlistNote.item_id == item_id)
    ).all()


def test_the_season_money_counts_prices_budgets_euros_and_spending(
    seeded_session: Session,
) -> None:
    _purchase(seeded_session, title="A", price=Decimal(10000), currency="CZK")
    _purchase(seeded_session, title="B", budget_czk=Decimal(5000))
    _purchase(seeded_session, title="C", price=Decimal(400), currency="EUR")
    _purchase(seeded_session, title="D")
    done = _plan(seeded_session, kind=WishKind.EQUIPMENT, title="E", season_target="2027/28")
    flow.fulfil(seeded_session, done, flow.Fulfilment(paid_czk=Decimal(2000)), TODAY)
    flow.set_budget(seeded_session, "2027/28", "20000")

    money = flow.season_money(seeded_session, "2027/28")

    assert money.committed_czk == Decimal(15000)
    assert money.committed_foreign == {"EUR": Decimal(400)}
    assert money.unpriced == 1
    assert money.spent_czk == Decimal(2000)
    assert money.left == Decimal(3000)
    assert not money.over
    with pytest.raises(flow.FlowError):
        flow.set_budget(seeded_session, "27/28", "1")


def test_the_board_sorts_by_priority_and_groups_by_status(seeded_session: Session) -> None:
    later = _purchase(seeded_session, title="Later", status=WishStatus.PLANNED)
    must = _purchase(
        seeded_session, title="Must", status=WishStatus.PLANNED, priority=WishPriority.MUST
    )
    _purchase(seeded_session, title="Idea")
    _plan(seeded_session, kind=WishKind.EQUIPMENT, title="Lids")
    closed = _purchase(seeded_session, title="Gone")
    flow.close(seeded_session, closed, WishStatus.DROPPED, "No", TODAY)

    result = flow.board(seeded_session, flow.BoardFilters(), TODAY)
    groups = dict(result.groups)

    assert [card.item.id for card in groups["planned"]] == [must.id, later.id]
    assert [card.item.title for card in groups["idea"]] == ["Idea"]
    assert result.counts == {
        "animals": 3,
        "pairs": 0,
        "equipment": 1,
        "offers": 0,
        "archive": 1,
    }
    archive = dict(flow.board(seeded_session, flow.BoardFilters(tab="archive"), TODAY).groups)
    assert [card.item.title for card in archive["dropped"]] == ["Gone"]
    found = flow.board(seeded_session, flow.BoardFilters(search="must"), TODAY)
    assert [card.item.title for groups_ in found.groups for card in groups_[1]] == ["Must"]


def test_a_decision_due_is_a_reminder(seeded_session: Session) -> None:
    from app.i18n import local_today

    today = local_today()
    item = _purchase(seeded_session, decide_by=today + timedelta(days=2))
    _purchase(seeded_session, title="Far", decide_by=today + timedelta(days=30))

    notices = [notice for notice in reminders.gather(seeded_session) if notice.topic == "wish"]

    assert [notice.params for notice in notices] == [{"item_id": item.id}]
    assert flow.due_state(item, today) == "soon"


def test_the_card_and_its_steps_on_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            item = _purchase(session, price=Decimal(9000), currency="CZK")
            item_id = item.id
        card = client.get(f"/wishlist/{item_id}").text
        token = client.cookies[CSRF_COOKIE]
        client.post(
            f"/wishlist/{item_id}/notes",
            data={"csrf_token": token, "kind": "decision", "body": "Going for it"},
        )
        client.post(
            f"/wishlist/{item_id}/offers",
            data={"csrf_token": token, "title": "Nice female", "price": "8500", "currency": "CZK"},
        )
        with session_scope() as session:
            offer_id = session.scalar(
                select(WishlistOffer.id).where(WishlistOffer.item_id == item_id)
            )
        client.post(
            f"/wishlist/offers/{offer_id}/choose", data={"csrf_token": token, "back": "plan"}
        )
        refused = client.post(
            f"/wishlist/{item_id}/close",
            data={"csrf_token": token, "outcome": "dropped", "reason": ""},
            follow_redirects=False,
        )
        removal = client.post(
            f"/wishlist/{item_id}/delete", data={"csrf_token": token}, follow_redirects=False
        )
        made = client.post(
            f"/wishlist/{item_id}/fulfil",
            data={
                "csrf_token": token,
                "paid_czk": "8500",
                "quarantine": "1",
                "quarantine_days": "30",
            },
            follow_redirects=False,
        )
        animal_page = client.get(made.headers["location"]).text
        archive = client.get("/wishlist?tab=archive").text
        after = client.get(f"/wishlist/{item_id}").text

    assert "It came true" in card
    assert "Postpone a season" in card
    assert "Going for it" in after
    assert "Nice female" in after
    assert "Say in a sentence why" in refused.headers["location"].replace("+", " ").replace(
        "%20", " "
    )
    assert (
        "Close+it+first" in removal.headers["location"]
        or "Close%20it%20first" in (removal.headers["location"])
    )
    assert made.status_code == HTTPStatus.SEE_OTHER
    assert "/animals/" in made.headers["location"]
    assert "Came from the plan" in animal_page
    assert "Clown het DG female" in archive
    assert "Open again" in after


def test_editing_a_closed_plan_keeps_it_closed(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            item = _purchase(session)
            flow.close(session, item, WishStatus.DROPPED, "No", TODAY)
            item_id = item.id
            species_id = item.species_id
        token = (
            client.get(f"/wishlist/{item_id}/edit").cookies.get(CSRF_COOKIE)
            or (client.cookies[CSRF_COOKIE])
        )
        client.post(
            f"/wishlist/{item_id}",
            data={
                "csrf_token": token,
                "title": "Renamed",
                "kind": "purchase",
                "status": "planned",
                "species_id": str(species_id),
                "gene_id": "",
            },
        )
        with session_scope() as session:
            saved = session.get(WishlistItem, item_id)
            assert saved is not None
            assert saved.title == "Renamed"
            assert saved.status is WishStatus.DROPPED


def test_an_offer_lives_on_its_own_and_ties_to_a_plan(seeded_session: Session) -> None:
    python = _python(seeded_session)
    form = flow.parse_offer(
        FormData({"title": "Pastel female", "species_id": str(python.id), "price": "200"})
    )
    loose = flow.add_offer(seeded_session, None, form)
    item = _purchase(seeded_session)

    assert loose.item_id is None
    assert [offer.id for offer in flow.loose_offers(seeded_session, item)] == [loose.id]
    flow.choose_offer(seeded_session, item, loose)
    assert loose.item_id == item.id
    assert item.chosen_offer_id == loose.id
    flow.unlink_offer(seeded_session, loose)
    assert loose.item_id is None
    assert loose.status is WishOfferStatus.OPEN
    assert item.chosen_offer_id is None
    bodies = [note.body for note in flow.notes_of(seeded_session, item.id)]
    assert any("taken off" in body for body in bodies)


def test_a_plan_is_made_of_an_offer(seeded_session: Session) -> None:
    form = flow.parse_offer(
        FormData(
            {
                "title": "Banana male",
                "species_id": str(_python(seeded_session).id),
                "sex": "M",
                "price": "300",
                "currency": "EUR",
            }
        )
    )
    offer = flow.add_offer(seeded_session, None, form)
    item = flow.plan_from_offer(seeded_session, offer, TODAY)

    assert item.kind is WishKind.PURCHASE
    assert item.status is WishStatus.PLANNED
    assert (item.sex, item.price, item.currency) == (Sex.MALE, Decimal("300.00"), "EUR")
    assert item.season_target == "2027/28"
    assert offer.status is WishOfferStatus.CHOSEN
    with pytest.raises(flow.FlowError):
        flow.plan_from_offer(seeded_session, offer, TODAY)


def test_removing_a_plan_keeps_its_offers(seeded_session: Session) -> None:
    item = _purchase(seeded_session)
    offer = _offer(seeded_session, item)
    flow.choose_offer(seeded_session, item, offer)
    flow.close(seeded_session, item, WishStatus.DROPPED, "No", TODAY)
    flow.remove(seeded_session, item)

    kept = seeded_session.get(WishlistOffer, offer.id)
    assert kept is not None
    assert kept.item_id is None
    assert kept.status is WishOfferStatus.OPEN


def test_pictures_of_an_offer_are_kept_and_forgotten(
    seeded_session: Session, tmp_path: Path
) -> None:
    from app.settings import get_settings

    settings = get_settings().model_copy(update={"media_path": str(tmp_path)})
    picture = BytesIO()
    Image.new("RGB", (40, 30), (200, 120, 40)).save(picture, format="PNG")
    offer = flow.add_offer(seeded_session, None, flow.parse_offer(FormData({"title": "x"})))
    photo = flow.add_photo(
        seeded_session, picture.getvalue(), "belly.png", offer=offer, settings=settings
    )
    full = tmp_path / photo.path

    assert full.is_file()
    assert photo.path.startswith(f"plans/offer-{offer.sync_id}/")
    assert flow.photos_of(seeded_session, offer_id=offer.id) == [photo]
    with pytest.raises(media.MediaError):
        flow.add_photo(seeded_session, b"%PDF-1.4", "a.pdf", offer=offer, settings=settings)
    flow.remove_offer(seeded_session, offer, settings)
    assert not full.exists()


def test_the_offers_tab_and_an_offer_on_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        client.get("/wishlist?tab=offers")
        token = client.cookies[CSRF_COOKIE]
        made = client.post(
            "/wishlist/offers",
            data={"csrf_token": token, "title": "Lesser female", "price": "150", "currency": "EUR"},
            follow_redirects=False,
        )
        page = client.get(made.headers["location"]).text
        tab = client.get("/wishlist?tab=offers").text
        refused = client.post("/wishlist/offers", data={"csrf_token": token, "title": ""})

    assert made.status_code == HTTPStatus.SEE_OTHER
    assert "Lesser female" in page
    assert "Make a plan of it" in page
    assert "Lesser female" in tab
    assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_keeper_in_euros_plans_in_euros_and_dollars_apart(
    seeded_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.settings import get_settings

    monkeypatch.setenv("HERPKEEPER_CURRENCY", "EUR")
    get_settings.cache_clear()

    assert wishlist.currencies()[0] == "EUR"
    assert wishlist.currencies().count("EUR") == 1
    assert "CZK" in wishlist.currencies()
    priced = flow.parse_offer(FormData({"title": "x", "price": "300"}))
    assert priced.currency == "EUR"

    _purchase(seeded_session, title="A", price=Decimal(300), currency="EUR")
    _purchase(seeded_session, title="B", budget_czk=Decimal(200))
    _purchase(seeded_session, title="C", price=Decimal(450), currency="USD")
    money = flow.season_money(seeded_session, "2027/28")

    assert money.committed_czk == Decimal(500)
    assert money.committed_foreign == {"USD": Decimal(450)}
    plan = _purchase(seeded_session, title="D", price=Decimal(250))
    assert flow.default_paid(seeded_session, plan) == Decimal(250)
    dollars = _purchase(seeded_session, title="E", price=Decimal(250), currency="USD")
    assert flow.default_paid(seeded_session, dollars) is None
    get_settings.cache_clear()
