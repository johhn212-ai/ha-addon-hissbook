"""Feeders by the litre: entering a volume, the estimate, and what it costs."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from http import HTTPStatus

import httpx2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import costs, feeders
from app import feeder_forms as forms
from app.db import session_scope
from app.enums import ColonyKind, StockReason
from app.ingress import CSRF_COOKIE
from app.models import Colony, FeederItem, FeederSpecies, StockMovement
from app.seeding import load_seed
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _token(client: httpx2.Client, path: str) -> str:
    client.get(path)
    return client.cookies[CSRF_COOKIE]


def _item(code: str, size_code: str) -> tuple[int, int | None]:
    with session_scope() as session:
        found = session.scalar(
            select(FeederItem)
            .join(FeederSpecies, FeederSpecies.id == FeederItem.species_id)
            .where(FeederSpecies.code == code, FeederItem.size_code == size_code)
        )
        assert found is not None
        return found.id, found.per_litre


def _colony(code: str, name: str = "Cricket box") -> int:
    with session_scope() as session:
        species = session.scalar(select(FeederSpecies).where(FeederSpecies.code == code))
        assert species is not None
        colony = Colony(
            name=name, kind=ColonyKind.CRICKET_STORAGE, species_id=species.id, active=True
        )
        session.add(colony)
        session.flush()
        return colony.id


def test_the_seed_gives_house_crickets_a_litre(seeded_session: Session) -> None:
    rows = seeded_session.execute(
        select(FeederSpecies.code, FeederItem.size_code, FeederItem.per_litre).join(
            FeederSpecies, FeederSpecies.id == FeederItem.species_id
        )
    )
    litres = {(code, size): per_litre for code, size, per_litre in rows}
    assert litres[("acheta_domesticus", "large")] == 1000
    assert litres[("acheta_domesticus", "medium")] == 2000
    assert litres[("cricket", "adult")] == 1000
    assert litres[("gryllus_assimilis", "medium")] is None
    assert litres[("acheta_domesticus", "mix")] == 1500
    assert litres[("gryllus_assimilis", "mix")] is None


def test_pieces_and_litres_convert_both_ways() -> None:
    assert feeders.pieces_for(Decimal("0.5"), 1000) == 500
    assert feeders.pieces_for(Decimal("0.3333"), 1000) == 333
    assert feeders.pieces_for(Decimal("0.0005"), 1000) == 1
    assert feeders.litres_for(450, 1000) == Decimal("0.45")
    assert feeders.litres_for(450, None) is None
    assert feeders.litres_for(450, 0) is None


def test_a_purchase_by_the_litre_is_written_as_its_estimated_count(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        item_id, per_litre = _item("acheta_domesticus", "large")
        assert per_litre == 1000
        response = client.post(
            f"/feeders/{colony_id}/purchase",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(item_id),
                "unit": "l",
                "count": "0,5",
                "price_total": "220",
                "supplier": "Acheta",
            },
            follow_redirects=False,
        )
        card = client.get(f"/feeders/{colony_id}")

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "of 0.5 l (≈ 500 pcs)" in card.text
    assert "1 l ≈ 1,000 pcs" in card.text
    with session_scope() as session:
        movement = session.scalar(select(StockMovement))
        assert movement is not None
        assert movement.reason is StockReason.PURCHASE
        assert movement.delta == 500
        assert movement.volume_ml == 500
        assert movement.price_total == Decimal("220.00")
        assert movement.unit_price is None


def test_the_purchase_form_offers_litres_and_pieces_in_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        colony_id = _colony("acheta_domesticus")
        card = client.get(f"/feeders/{colony_id}")

    assert card.status_code == HTTPStatus.OK
    assert 'name="unit"' in card.text
    assert "koupeno na litry" in card.text
    assert "koupeno na kusy" in card.text
    assert 'data-per-litre="1000"' in card.text


def test_a_litre_of_a_size_without_one_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("gryllus_assimilis")
        item_id, per_litre = _item("gryllus_assimilis", "medium")
        assert per_litre is None
        response = client.post(
            f"/feeders/{colony_id}/purchase",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(item_id),
                "unit": "l",
                "count": "1",
            },
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "no count per litre" in response.text
    with session_scope() as session:
        assert session.scalar(select(StockMovement)) is None


def test_a_volume_out_of_range_or_unreadable_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        item_id, _ = _item("acheta_domesticus", "large")
        token = _token(client, f"/feeders/{colony_id}")
        answers = [
            client.post(
                f"/feeders/{colony_id}/purchase",
                data={"csrf_token": token, "item_id": str(item_id), "unit": "l", "count": raw},
                follow_redirects=False,
            )
            for raw in ("0", "-1", "51", "abc", "0,0001")
        ]

    assert all(answer.status_code == HTTPStatus.BAD_REQUEST for answer in answers)
    with session_scope() as session:
        assert session.scalar(select(StockMovement)) is None


def test_a_count_in_litres_writes_the_difference_in_pieces(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        item_id, _ = _item("acheta_domesticus", "large")
        token = _token(client, f"/feeders/{colony_id}")
        client.post(
            f"/feeders/{colony_id}/purchase",
            data={"csrf_token": token, "item_id": str(item_id), "unit": "l", "count": "1"},
            follow_redirects=False,
        )
        client.post(
            f"/feeders/{colony_id}/count",
            data={"csrf_token": token, "item_id": str(item_id), "unit": "l", "count": "0.3"},
            follow_redirects=False,
        )
        stock = client.get("/feeders")

    assert "≈ 0.3 l" in stock.text
    with session_scope() as session:
        census = session.scalar(
            select(StockMovement).where(StockMovement.reason == StockReason.CENSUS)
        )
        assert census is not None
        assert census.delta == -700
        assert census.volume_ml is None


def test_a_count_of_zero_litres_empties_the_box(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        item_id, _ = _item("acheta_domesticus", "large")
        token = _token(client, f"/feeders/{colony_id}")
        client.post(
            f"/feeders/{colony_id}/purchase",
            data={"csrf_token": token, "item_id": str(item_id), "count": "120"},
            follow_redirects=False,
        )
        response = client.post(
            f"/feeders/{colony_id}/count",
            data={"csrf_token": token, "item_id": str(item_id), "unit": "l", "count": "0"},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        deltas = sum(row.delta for row in session.scalars(select(StockMovement)))
        assert deltas == 0


def test_the_keeper_sets_their_own_litre_and_the_seed_keeps_it(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        item_id, _ = _item("acheta_domesticus", "large")
        token = _token(client, "/feeders")
        saved = client.post(
            "/feeders/per-litre",
            data={"csrf_token": token, "item_id": str(item_id), "per_litre": "1200"},
            follow_redirects=False,
        )
        refused = client.post(
            "/feeders/per-litre",
            data={"csrf_token": token, "item_id": str(item_id), "per_litre": "0"},
            follow_redirects=False,
        )

    assert saved.status_code == HTTPStatus.SEE_OTHER
    assert refused.status_code == HTTPStatus.BAD_REQUEST
    with session_scope() as session:
        load_seed(session)
    assert _item("acheta_domesticus", "large")[1] == 1200


def test_the_seed_fills_a_litre_that_is_missing(seeded_session: Session) -> None:
    item = seeded_session.scalar(
        select(FeederItem)
        .join(FeederSpecies, FeederSpecies.id == FeederItem.species_id)
        .where(FeederSpecies.code == "acheta_domesticus", FeederItem.size_code == "medium")
    )
    assert item is not None
    item.per_litre = None
    seeded_session.flush()

    load_seed(seeded_session)

    assert item.per_litre == 2000


def test_a_total_price_is_what_the_batch_cost(seeded_session: Session) -> None:
    species = seeded_session.scalar(
        select(FeederSpecies).where(FeederSpecies.code == "acheta_domesticus")
    )
    assert species is not None
    colony = Colony(
        name="Litre box", kind=ColonyKind.CRICKET_STORAGE, species_id=species.id, active=True
    )
    seeded_session.add(colony)
    seeded_session.flush()
    item = feeders.items_of(seeded_session, species.id)[-1]
    feeders.record(
        seeded_session,
        colony,
        item,
        1000,
        StockReason.PURCHASE,
        ts=datetime(2025, 9, 1, 10, tzinfo=UTC),
        price_total=Decimal("395"),
        volume_ml=1000,
    )

    book = costs.ledger(seeded_session, costs.Season(start=date(2025, 7, 1)))

    assert [line.cost for line in book.purchases] == [Decimal("395.00")]
    assert book.feed_bought == Decimal("395.00")


def test_pieces_stay_the_default_when_no_unit_is_sent() -> None:
    from starlette.datastructures import FormData

    form = forms.parse_purchase_form(
        FormData([("item_id", "1"), ("count", "40"), ("unit_price", "2")]), date(2026, 1, 1)
    )
    assert form.valid
    assert form.count == 40
    assert form.litres is None
    assert form.volume_ml is None


def _buy(client: httpx2.Client, colony_id: int, size: str, count: str, unit: str = "pcs") -> None:
    item_id, _ = _item("acheta_domesticus", size)
    client.post(
        f"/feeders/{colony_id}/purchase",
        data={
            "csrf_token": _token(client, f"/feeders/{colony_id}"),
            "item_id": str(item_id),
            "unit": unit,
            "count": count,
        },
        follow_redirects=False,
    )


def _threshold(size: str, value: int) -> None:
    with session_scope() as session:
        item = session.scalar(
            select(FeederItem)
            .join(FeederSpecies, FeederSpecies.id == FeederItem.species_id)
            .where(FeederSpecies.code == "acheta_domesticus", FeederItem.size_code == size)
        )
        assert item is not None
        item.min_stock = value


def _sizes() -> dict[str, feeders.SizeStock]:
    with session_scope() as session:
        species = session.scalar(
            select(FeederSpecies).where(FeederSpecies.code == "acheta_domesticus")
        )
        assert species is not None
        block = feeders.stock_of(session, species)
        return {size.item.size_code: size for size in block.sizes}


def test_a_mix_bought_by_the_litre_is_its_own_size(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        _buy(client, colony_id, "mix", "1", "l")
        card = client.get(f"/feeders/{colony_id}")

    sizes = _sizes()
    assert sizes["mix"].quantity == 1500
    assert sizes["mix"].mix
    assert sizes["large"].quantity == 0
    assert "Sort the mix" in card.text


def test_the_mix_makes_up_short_sizes_counting_each_animal_once(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        _buy(client, colony_id, "mix", "150")
        _buy(client, colony_id, "medium", "50")
        _buy(client, colony_id, "large", "50")
        _threshold("medium", 150)
        _threshold("large", 150)
        stock = client.get("/feeders")

    sizes = _sizes()
    # Medium is smaller, so it takes the 100 it lacks first; large gets the 50 left.
    assert sizes["medium"].backup == 100
    assert sizes["medium"].covered
    assert not sizes["medium"].low
    assert sizes["large"].backup == 50
    assert sizes["large"].low
    assert "Covered by the mix" in stock.text


def test_a_species_without_a_mix_warns_as_before(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        _buy(client, colony_id, "large", "50")
        _threshold("large", 100)

    sizes = _sizes()
    assert sizes["large"].backup == 0
    assert sizes["large"].low


def test_sorting_the_mix_moves_the_count_into_a_size(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        _buy(client, colony_id, "mix", "1", "l")
        large_id, _ = _item("acheta_domesticus", "large")
        response = client.post(
            f"/feeders/{colony_id}/sort",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(large_id),
                "unit": "l",
                "count": "0,3",
            },
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    sizes = _sizes()
    assert sizes["large"].quantity == 300
    assert sizes["mix"].quantity == 1200
    with session_scope() as session:
        moved = list(
            session.scalars(
                select(StockMovement).where(StockMovement.reason == StockReason.TRANSFER)
            )
        )
        assert sorted(row.delta for row in moved) == [-300, 300]


def test_sorting_more_than_the_mix_holds_or_into_the_mix_is_refused(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("acheta_domesticus")
        _buy(client, colony_id, "mix", "100")
        token = _token(client, f"/feeders/{colony_id}")
        large_id, _ = _item("acheta_domesticus", "large")
        mix_id, _ = _item("acheta_domesticus", "mix")
        too_many = client.post(
            f"/feeders/{colony_id}/sort",
            data={"csrf_token": token, "item_id": str(large_id), "count": "101"},
            follow_redirects=False,
        )
        into_mix = client.post(
            f"/feeders/{colony_id}/sort",
            data={"csrf_token": token, "item_id": str(mix_id), "count": "10"},
            follow_redirects=False,
        )

    assert too_many.status_code == HTTPStatus.BAD_REQUEST
    assert "only 100" in too_many.text
    assert into_mix.status_code == HTTPStatus.BAD_REQUEST
    with session_scope() as session:
        assert (
            session.scalar(
                select(StockMovement).where(StockMovement.reason == StockReason.TRANSFER)
            )
            is None
        )
