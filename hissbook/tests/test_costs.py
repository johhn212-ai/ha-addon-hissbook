"""A season's money: typed expenses, feeders bought in batches and closed sales."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from http import HTTPStatus

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import costs, feeders, sales
from app.db import session_scope
from app.enums import (
    AnimalStatus,
    ColonyKind,
    ExpenseCategory,
    Sex,
    StockReason,
)
from app.ingress import CSRF_COOKIE
from app.models import Animal, Colony, Expense, FeederSpecies, Sale, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
SEASON = costs.Season(start=date(2025, 7, 1))


def _crickets(session: Session) -> Colony:
    species = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "cricket"))
    assert species is not None
    colony = Colony(
        name="Cvrcci", kind=ColonyKind.CRICKET_STORAGE, species_id=species.id, active=True
    )
    session.add(colony)
    session.flush()
    return colony


def _buy(session: Session, colony: Colony, count: int, price: str | None, day: date) -> None:
    item = feeders.items_of(session, colony.species_id)[0]
    feeders.record(
        session,
        colony,
        item,
        count,
        StockReason.PURCHASE,
        ts=datetime(day.year, day.month, day.day, 10, tzinfo=UTC),
        unit_price=Decimal(price) if price is not None else None,
        supplier="Obchod",
    )


def _sold(session: Session, uid: str, price: str, day: date) -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id, sex=Sex.MALE, status=AnimalStatus.HOLDBACK)
    session.add(animal)
    session.flush()
    sales.offer(session, animal, {"asking_price": price})
    session.add(animal)
    sale = sales.sale_of(session, animal)
    assert sale is not None
    sale.price = Decimal(price)
    sale.sold_at = datetime(day.year, day.month, day.day, 10, tzinfo=UTC)
    animal.status = AnimalStatus.SOLD
    session.flush()
    return animal


def _expense(session: Session, day: date, category: str, amount: str) -> Expense:
    return costs.add_expense(
        session, {"date": day.isoformat(), "category": category, "amount": amount}
    )


@pytest.mark.parametrize(
    ("day", "label"),
    [
        (date(2026, 7, 1), "2026/27"),
        (date(2026, 6, 30), "2025/26"),
        (date(2027, 1, 15), "2026/27"),
        (date(2099, 12, 31), "2099/00"),
    ],
)
def test_a_season_runs_from_july_to_june(day: date, label: str) -> None:
    assert costs.season_of(day).label == label


def test_a_season_is_read_as_written() -> None:
    season = costs.parse_season("2025/26")

    assert season.start == date(2025, 7, 1)
    assert season.end == date(2026, 7, 1)
    earlier = costs.previous(season)
    later = costs.following(season)
    assert earlier is not None
    assert later is not None
    assert (earlier.label, later.label) == ("2024/25", "2026/27")


def test_the_seasons_end_where_a_date_can_still_name_them() -> None:
    assert costs.previous(costs.parse_season("2000/01")) is None
    assert costs.following(costs.parse_season("9998/99")) is None


@pytest.mark.parametrize("written", ["2025/27", "2025", "25/26", "1999/00", "abcd/ef", "9999/00"])
def test_a_season_that_is_not_one_is_refused(written: str) -> None:
    with pytest.raises(costs.CostError) as raised:
        costs.parse_season(written)

    assert raised.value.reason == costs.REASON_SEASON


def test_an_expense_is_written_down(seeded_session: Session) -> None:
    expense = costs.add_expense(
        seeded_session,
        {"date": "2025-10-02", "category": "vet", "amount": "1 250,50", "note": "Kontrola"},
    )

    assert expense.category is ExpenseCategory.VET
    assert expense.amount == Decimal("1250.50")
    assert expense.note == "Kontrola"


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({"date": "2025-10-02", "category": "vet", "amount": "0"}, costs.REASON_AMOUNT),
        ({"date": "2025-10-02", "category": "vet", "amount": "-5"}, costs.REASON_AMOUNT),
        ({"date": "2025-10-02", "category": "vet", "amount": ""}, costs.REASON_AMOUNT),
        ({"date": "2025-10-02", "category": "rent", "amount": "5"}, costs.REASON_CATEGORY),
        ({"date": "yesterday", "category": "vet", "amount": "5"}, costs.REASON_DATE),
        ({"date": "1999-12-31", "category": "vet", "amount": "5"}, costs.REASON_DATE),
    ],
)
def test_an_expense_that_is_not_one_is_refused(
    seeded_session: Session, values: dict[str, str], reason: str
) -> None:
    with pytest.raises(costs.CostError) as raised:
        costs.add_expense(seeded_session, values)

    assert raised.value.reason == reason


def test_an_expense_in_the_future_is_refused(seeded_session: Session) -> None:
    tomorrow = (sales.local_today() + timedelta(days=1)).isoformat()

    with pytest.raises(costs.CostError) as raised:
        costs.add_expense(seeded_session, {"date": tomorrow, "category": "vet", "amount": "5"})

    assert raised.value.reason == costs.REASON_DATE


def test_the_ledger_adds_up_what_the_database_holds(seeded_session: Session) -> None:
    _expense(seeded_session, date(2025, 7, 1), "energy", "900")
    _expense(seeded_session, date(2025, 12, 24), "vet", "1250.50")
    _expense(seeded_session, date(2026, 6, 30), "equipment", "3000")
    _expense(seeded_session, date(2026, 7, 1), "energy", "999")  # the next season
    _expense(seeded_session, date(2025, 6, 30), "energy", "888")  # the season before
    colony = _crickets(seeded_session)
    _buy(seeded_session, colony, 200, "1.25", date(2025, 9, 3))
    _buy(seeded_session, colony, 100, None, date(2025, 9, 10))  # no price, costs nothing
    _buy(seeded_session, colony, 300, "1.10", date(2026, 8, 1))  # the next season
    _sold(seeded_session, "EC-0001", "3500", date(2026, 3, 15))
    _sold(seeded_session, "EC-0002", "2800", date(2026, 7, 2))  # the next season

    book = costs.ledger(seeded_session, SEASON)

    assert book.by_category[ExpenseCategory.ENERGY] == Decimal("900.00")
    assert book.by_category[ExpenseCategory.VET] == Decimal("1250.50")
    assert book.by_category[ExpenseCategory.EQUIPMENT] == Decimal("3000.00")
    assert book.by_category[ExpenseCategory.FOOD] == Decimal("0.00")
    assert book.feed_bought == Decimal("250.00")
    assert book.costs == Decimal("5400.50")
    assert book.revenue == Decimal("3500.00")
    assert book.result == Decimal("-1900.50")
    assert [line.animal.uid for line in book.sales if line.animal] == ["EC-0001"]


def test_an_offered_animal_has_earned_nothing_yet(seeded_session: Session) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid="EC-0003", species_id=species.id, sex=Sex.FEMALE)
    seeded_session.add(animal)
    seeded_session.flush()
    sales.offer(seeded_session, animal, {"asking_price": "5000"})

    book = costs.ledger(seeded_session, costs.season_of(sales.local_today()))

    assert book.revenue == Decimal("0.00")
    assert seeded_session.scalar(select(Sale)) is not None


def test_the_seasons_on_record_start_with_the_current_one(seeded_session: Session) -> None:
    _expense(seeded_session, date(2023, 11, 1), "vet", "100")
    _sold(seeded_session, "EC-0004", "1000", date(2021, 8, 1))

    seasons = [season.label for season in costs.seasons_on_record(seeded_session)]

    current = costs.season_of(sales.local_today()).label
    assert seasons[0] == current
    assert "2023/24" in seasons
    assert "2021/22" in seasons
    assert seasons == sorted(seasons, reverse=True)


def _token(client: httpx2.Client) -> str:
    client.get("/costs")
    return client.cookies[CSRF_COOKIE]


def test_the_money_screen_is_in_the_menu(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/")

    assert "/costs" in page.text


def test_an_expense_written_on_the_screen_shows_in_its_season(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/costs/expenses",
            data={
                "csrf_token": _token(client),
                "date": "2025-11-05",
                "category": "equipment",
                "amount": "1 990",
                "note": "Termostat",
            },
            follow_redirects=False,
        )
        page = client.get(response.headers["location"])

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "season=2025%2F26" in response.headers["location"]
    assert "Termostat" in page.text
    assert "1,990.00" in page.text


def test_a_wrong_amount_is_named_on_the_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/costs/expenses",
            data={
                "csrf_token": _token(client),
                "date": "2025-11-05",
                "category": "equipment",
                "amount": "hodně",
            },
        )

    assert "An amount is a number above zero" in response.text
    with session_scope() as session:
        assert session.scalar(select(Expense)) is None


def test_an_expense_is_taken_back_out(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            expense_id = _expense(session, date(2025, 11, 5), "vet", "300").id
        response = client.post(
            f"/costs/expenses/{expense_id}/delete",
            data={"csrf_token": _token(client)},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        assert session.get(Expense, expense_id) is None


@pytest.mark.parametrize("season", ["next-year", "9999/00"])
def test_an_unknown_season_shows_the_current_one(build_client: ClientFactory, season: str) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(f"/costs?season={season}")

    assert page.status_code == HTTPStatus.OK
    assert "A season is written like 2026/27" in page.text


def test_the_last_season_has_no_way_further(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/costs?season=9998/99")

    assert page.status_code == HTTPStatus.OK
    assert "season=9999" not in page.text
