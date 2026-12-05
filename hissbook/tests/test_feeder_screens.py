"""The feeder screens: the stock, a colony card, and writing something down."""

from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import ColonyKind, StockReason
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.models import Colony, FeederItem, FeederSpecies, Litter, StockMovement
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _token(client: httpx2.Client, path: str = "/feeders") -> str:
    client.get(path)
    return client.cookies[CSRF_COOKIE]


def _species_id(code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(FeederSpecies).where(FeederSpecies.code == code))
        assert found is not None
        return found.id


def _size_id(code: str, size_code: str) -> int:
    with session_scope() as session:
        found = session.scalar(
            select(FeederItem)
            .join(FeederSpecies, FeederSpecies.id == FeederItem.species_id)
            .where(FeederSpecies.code == code, FeederItem.size_code == size_code)
        )
        assert found is not None
        return found.id


def _colony(code: str, kind: ColonyKind, name: str = "Bin one") -> int:
    with session_scope() as session:
        species = session.scalar(select(FeederSpecies).where(FeederSpecies.code == code))
        assert species is not None
        colony = Colony(name=name, kind=kind, species_id=species.id, active=True)
        session.add(colony)
        session.flush()
        return colony.id


def test_the_stock_screen_lists_the_feeders_a_colony_keeps(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        empty = client.get("/feeders")
        _colony("mastomys_natalensis", ColonyKind.RODENT_BREEDING)
        page = client.get("/feeders")

    assert empty.status_code == HTTPStatus.OK
    assert "No colonies yet" in empty.text
    assert 'href="/catalogue/feeders"' in empty.text
    assert "Natal multimammate mouse" in page.text
    assert "Pinky" in page.text
    assert "Dubia roach" not in page.text


def test_the_stock_screen_is_czech_when_asked_in_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        _colony("mastomys_natalensis", ColonyKind.RODENT_BREEDING)
        page = client.get("/feeders")

    assert "Krmivo" in page.text
    assert "Holátko" in page.text
    assert "Mastomyš" in page.text
    assert "In stock" not in page.text


def test_a_colony_can_be_created_from_the_form(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        form = client.get("/feeders/new")
        response = client.post(
            "/feeders/new",
            data={
                "csrf_token": client.cookies[CSRF_COOKIE],
                "name": "Mastomys one",
                "kind": ColonyKind.RODENT_BREEDING.value,
                "species_id": str(_species_id("mastomys_natalensis")),
                "active": "1",
            },
            follow_redirects=False,
        )

    assert form.status_code == HTTPStatus.OK
    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        colony = session.scalar(select(Colony))
        assert colony is not None
        assert colony.name == "Mastomys one"
        assert colony.kind is ColonyKind.RODENT_BREEDING


def test_a_colony_kind_that_does_not_fit_the_species_is_refused(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/feeders/new",
            data={
                "csrf_token": _token(client),
                "name": "Crickets in a rodent rack",
                "kind": ColonyKind.RODENT_BREEDING.value,
                "species_id": str(_species_id("cricket")),
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "does not keep this species" in response.text
    with session_scope() as session:
        assert session.scalar(select(Colony)) is None


def test_two_colonies_cannot_share_a_name(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        response = client.post(
            "/feeders/new",
            data={
                "csrf_token": _token(client),
                "name": "Bin one",
                "kind": ColonyKind.ROACH.value,
                "species_id": str(_species_id("blaptica_dubia")),
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "already exists" in response.text


def test_a_litter_written_down_shows_up_on_the_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("mastomys_natalensis", ColonyKind.RODENT_BREEDING, "Mastomys one")
        born = (local_today() - timedelta(days=9)).isoformat()

        written = client.post(
            f"/feeders/{colony_id}/litter",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "born_date": born,
                "count_born": "8",
                "note": "first of the season",
            },
            follow_redirects=False,
        )
        card = client.get(f"/feeders/{colony_id}")

    assert written.status_code == HTTPStatus.SEE_OTHER
    assert "Fuzzy" in card.text
    assert "first of the season" in card.text
    with session_scope() as session:
        litter = session.scalar(select(Litter))
        assert litter is not None
        assert litter.count_born == 8
        assert session.scalar(select(StockMovement)) is None


def test_a_litter_of_none_is_refused_and_nothing_is_written(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("mastomys_natalensis", ColonyKind.RODENT_BREEDING, "Mastomys one")

        response = client.post(
            f"/feeders/{colony_id}/litter",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "born_date": local_today().isoformat(),
                "count_born": "0",
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    with session_scope() as session:
        assert session.scalar(select(Litter)) is None


def test_a_litter_cannot_be_born_tomorrow(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("mastomys_natalensis", ColonyKind.RODENT_BREEDING, "Mastomys one")
        tomorrow = (local_today() + timedelta(days=1)).isoformat()

        response = client.post(
            f"/feeders/{colony_id}/litter",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "born_date": tomorrow,
                "count_born": "5",
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "cannot be in the future" in response.text


def test_a_harvest_adds_to_the_stock(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        client.post(
            f"/feeders/{colony_id}/harvest",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(_size_id("blaptica_dubia", "m")),
                "count": "120",
            },
            follow_redirects=False,
        )
        page = client.get("/feeders")

    assert "120" in page.text
    with session_scope() as session:
        movement = session.scalar(select(StockMovement))
        assert movement is not None
        assert movement.delta == 120
        assert movement.reason is StockReason.HARVEST


def test_a_size_of_another_species_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        response = client.post(
            f"/feeders/{colony_id}/harvest",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(_size_id("cricket", "small")),
                "count": "10",
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "does not belong to the species" in response.text
    with session_scope() as session:
        assert session.scalar(select(StockMovement)) is None


def test_a_purchase_shows_as_a_batch_with_its_age(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("cricket", ColonyKind.CRICKET_STORAGE, "Cricket box")
        bought = (local_today() - timedelta(days=20)).isoformat()

        client.post(
            f"/feeders/{colony_id}/purchase",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(_size_id("cricket", "medium")),
                "count": "500",
                "day": bought,
                "unit_price": "0,80",
                "supplier": "The shop on the corner",
            },
            follow_redirects=False,
        )
        card = client.get(f"/feeders/{colony_id}")
        stock = client.get("/feeders")

    assert "The shop on the corner" in card.text
    assert "20 days old" in card.text
    assert "Old batches" in stock.text
    with session_scope() as session:
        movement = session.scalar(select(StockMovement))
        assert movement is not None
        assert movement.reason is StockReason.PURCHASE
        assert movement.supplier == "The shop on the corner"


def test_a_count_that_agrees_writes_nothing(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")
        item_id = str(_size_id("blaptica_dubia", "l"))
        token = _token(client, f"/feeders/{colony_id}")
        client.post(
            f"/feeders/{colony_id}/harvest",
            data={"csrf_token": token, "item_id": item_id, "count": "60"},
            follow_redirects=False,
        )

        client.post(
            f"/feeders/{colony_id}/count",
            data={"csrf_token": token, "item_id": item_id, "count": "60"},
            follow_redirects=False,
        )

    with session_scope() as session:
        reasons = [movement.reason for movement in session.scalars(select(StockMovement))]
        assert reasons == [StockReason.HARVEST]


def test_a_count_that_differs_writes_the_difference(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")
        item_id = str(_size_id("blaptica_dubia", "l"))
        token = _token(client, f"/feeders/{colony_id}")
        client.post(
            f"/feeders/{colony_id}/harvest",
            data={"csrf_token": token, "item_id": item_id, "count": "60"},
            follow_redirects=False,
        )

        client.post(
            f"/feeders/{colony_id}/count",
            data={"csrf_token": token, "item_id": item_id, "count": "41"},
            follow_redirects=False,
        )

    with session_scope() as session:
        census = session.scalar(
            select(StockMovement).where(StockMovement.reason == StockReason.CENSUS)
        )
        assert census is not None
        assert census.delta == -19


def test_a_loss_takes_stock_away_and_keeps_culling_apart_from_dying(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")
        item_id = str(_size_id("blaptica_dubia", "adult"))
        token = _token(client, f"/feeders/{colony_id}")
        client.post(
            f"/feeders/{colony_id}/harvest",
            data={"csrf_token": token, "item_id": item_id, "count": "40"},
            follow_redirects=False,
        )

        client.post(
            f"/feeders/{colony_id}/loss",
            data={"csrf_token": token, "item_id": item_id, "count": "7", "reason": "cull"},
            follow_redirects=False,
        )

    with session_scope() as session:
        cull = session.scalar(select(StockMovement).where(StockMovement.reason == StockReason.CULL))
        assert cull is not None
        assert cull.delta == -7


def test_a_loss_that_is_neither_dying_nor_culling_is_refused(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        response = client.post(
            f"/feeders/{colony_id}/loss",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(_size_id("blaptica_dubia", "adult")),
                "count": "3",
                "reason": StockReason.PURCHASE.value,
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    with session_scope() as session:
        assert session.scalar(select(StockMovement)) is None


def test_the_low_stock_threshold_can_be_set_from_the_screen(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        item_id = _size_id("cricket", "adult")
        _colony("cricket", ColonyKind.CRICKET_STORAGE, "Cricket box")

        response = client.post(
            "/feeders/threshold",
            data={"csrf_token": _token(client), "item_id": str(item_id), "min_stock": "250"},
            follow_redirects=False,
        )
        page = client.get("/feeders")

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "Running low" in page.text
    with session_scope() as session:
        item = session.get(FeederItem, item_id)
        assert item is not None
        assert item.min_stock == 250


def test_a_colony_that_is_not_there_is_a_not_found(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/feeders/4242")

    assert page.status_code == HTTPStatus.NOT_FOUND


def test_a_litter_cannot_be_written_against_a_bin_of_crickets(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("cricket", ColonyKind.CRICKET_STORAGE, "Cricket box")

        response = client.post(
            f"/feeders/{colony_id}/litter",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "born_date": local_today().isoformat(),
                "count_born": "5",
            },
        )

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_the_species_of_a_colony_cannot_be_changed(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        client.post(
            f"/feeders/{colony_id}/edit",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "name": "Bin one",
                "kind": ColonyKind.ROACH.value,
                "species_id": str(_species_id("cricket")),
                "active": "1",
            },
            follow_redirects=False,
        )

    with session_scope() as session:
        colony = session.get(Colony, colony_id)
        assert colony is not None
        assert colony.species_id == _species_id("blaptica_dubia")


def test_a_colony_can_be_closed_from_its_form(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        client.post(
            f"/feeders/{colony_id}/edit",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "name": "Bin one",
                "kind": ColonyKind.ROACH.value,
            },
            follow_redirects=False,
        )
        page = client.get("/feeders")

    assert "Closed" in page.text
    with session_scope() as session:
        colony = session.get(Colony, colony_id)
        assert colony is not None
        assert not colony.active


def test_the_feeders_screen_is_in_the_menu(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/")

    assert "/feeders" in page.text


def test_an_empty_colony_offers_to_be_taken_away(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        page = client.get(f"/feeders/{colony_id}")

    assert "Remove the colony" in page.text
    assert "Nothing has been written against it yet." in page.text
    assert f"/feeders/{colony_id}/delete" in page.text


def test_a_colony_with_records_says_what_goes_with_it(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")
        client.post(
            f"/feeders/{colony_id}/harvest",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "item_id": str(_size_id("blaptica_dubia", "adult")),
                "count": "10",
            },
        )

        page = client.get(f"/feeders/{colony_id}")

    assert "1 stock record goes with it" in page.text
    assert "close the colony instead" in page.text


def test_an_empty_colony_is_taken_away(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("blaptica_dubia", ColonyKind.ROACH, "Bin one")

        response = client.post(
            f"/feeders/{colony_id}/delete",
            data={"csrf_token": _token(client, f"/feeders/{colony_id}")},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        assert session.get(Colony, colony_id) is None


def test_a_colony_with_records_is_refused_even_if_the_button_is_forged(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony_id = _colony("mastomys_natalensis", ColonyKind.RODENT_BREEDING, "Group one")
        client.post(
            f"/feeders/{colony_id}/litter",
            data={
                "csrf_token": _token(client, f"/feeders/{colony_id}"),
                "born_date": local_today().isoformat(),
                "count_born": "8",
            },
        )

        response = client.post(
            f"/feeders/{colony_id}/delete",
            data={"csrf_token": _token(client, f"/feeders/{colony_id}")},
        )

    assert response.status_code == HTTPStatus.CONFLICT
    assert "Confirm the removal" in response.text
    with session_scope() as session:
        colony = session.get(Colony, colony_id)
        assert colony is not None
        assert session.scalar(select(Litter).where(Litter.colony_id == colony_id)) is not None
