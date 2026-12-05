"""Feeder stock drawn as bars: one scale per species, a mark at each threshold."""

from __future__ import annotations

import re

from app.enums import ColonyKind
from app.feeders import SizeStock, SpeciesStock
from app.models import FeederItem, FeederSpecies
from tests.conftest import ClientFactory
from tests.test_feeder_screens import ENGLISH, _colony, _size_id, _token


def _size(quantity: int, threshold: int = 0) -> SizeStock:
    return SizeStock(item=FeederItem(min_stock=threshold), quantity=quantity)


def _species(*sizes: SizeStock) -> SpeciesStock:
    return SpeciesStock(species=FeederSpecies(), sizes=list(sizes))


def test_the_fullest_size_fills_its_bar() -> None:
    block = _species(_size(40), _size(10))

    assert block.scale == 40
    assert block.sizes[0].share(block.scale) == 1.0
    assert block.sizes[1].share(block.scale) == 0.25


def test_a_threshold_is_never_drawn_at_the_very_end_of_a_bar() -> None:
    """With little in stock, the bar reaches half again past the highest threshold."""
    block = _species(_size(3, threshold=20), _size(0, threshold=10))

    assert block.scale == 30
    assert block.sizes[0].mark(block.scale) == round(20 / 30, 4)
    assert block.sizes[1].share(block.scale) == 0.0


def test_less_than_nothing_draws_an_empty_bar_and_an_empty_species_a_scale_of_one() -> None:
    block = _species(_size(-4))

    assert block.scale == 1
    assert block.sizes[0].share(block.scale) == 0.0
    assert _species().scale == 1


def test_the_stock_page_draws_the_bars_and_folds_the_thresholds_away(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        item_id = _size_id("cricket", "adult")
        _colony("cricket", ColonyKind.CRICKET_STORAGE, "Cricket box")
        client.post(
            "/feeders/threshold",
            data={"csrf_token": _token(client), "item_id": str(item_id), "min_stock": "50"},
        )
        page = client.get("/feeders").text

    assert 'class="stock-grid"' in page
    assert 'class="level-mark"' in page
    assert re.search(r"--fill: 0\.0; --mark: 0\.6667", page)
    assert "Warn below 50" in page
    details = page[page.index("<summary>Change when to warn</summary>") :]
    assert 'name="min_stock"' in details[: details.index("</details>")]
