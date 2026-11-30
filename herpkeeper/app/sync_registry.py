"""Which tables travel when collections are put together, and how a row is known.

Every table of the model is in exactly one category, and a test fails when a
new table is not, so the rule is decided when the table is written rather than
when the first two devices disagree about it:

- CATALOG: the shipped catalogue. A row from it has a `catalog_key`, the same
  in every install, and a `sync_id` derived from that key. A row the keeper
  wrote into the same table (a species of their own) has no key and a random
  `sync_id`.
- SYNCED: what the keeper records. Every row has a random `sync_id`, given
  when it is written and kept through backups, exports and any device it is
  copied to.
- LOCAL_ONLY: what only makes sense in this install: the log of backups, the
  notices already sent, the Home Assistant entities a place is bound to. No
  identity beyond the local `id`.

Nothing is synchronised yet. The categories are the groundwork, so that the
identities exist, with data, before anything depends on them.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class SyncCategory(StrEnum):
    """How a table's rows are known beyond this database."""

    CATALOG = "catalog"
    SYNCED = "synced"
    LOCAL_ONLY = "local_only"


_CATALOG: Final[tuple[str, ...]] = (
    "climate_target",
    "combo_warning",
    "feeder_item",
    "feeder_species",
    "gene",
    "gene_alias",
    "gene_complex",
    "gene_line",
    "gene_line_compatible",
    "housing_rule",
    "named_combo",
    "plant",
    "species",
    "species_bedding",
    "species_diet",
    "species_plant",
    "species_substrate",
    "species_supplement",
    "substrate",
    "substrate_component",
    "substrate_mix",
    "substrate_mix_part",
    "supplement_product",
)
_SYNCED: Final[tuple[str, ...]] = (
    "animal",
    "animal_gene",
    "box_model",
    "breeder_profile",
    "cabinet",
    "circuit",
    "clutch",
    "colony",
    "colony_breeders",
    "colony_chore",
    "colony_chore_log",
    "feeder_price",
    "compartment",
    "document",
    "egg_removal",
    "enclosure",
    "event",
    "expense",
    "health_case",
    "health_entry",
    "housing_template",
    "litter",
    "maintenance_item",
    "maintenance_log",
    "medication",
    "pairing",
    "pairing_event",
    "placement",
    "quarantine",
    "rack",
    "rack_column",
    "reminder",
    "room",
    "sale",
    # A shipped row the keeper took away stays away on every device.
    "seed_dismissal",
    "stock_movement",
    "wishlist_gene",
    "wishlist_item",
    "wishlist_note",
    "wishlist_offer",
    "wishlist_pairing",
    "wishlist_photo",
    "wishlist_season",
)
_LOCAL_ONLY: Final[tuple[str, ...]] = (
    "backup_run",
    # Entity ids of this Home Assistant; another install has other entities.
    "entity_binding",
    "sent_notice",
)

REGISTRY: Final[MappingProxyType[str, SyncCategory]] = MappingProxyType(
    {
        **dict.fromkeys(_CATALOG, SyncCategory.CATALOG),
        **dict.fromkeys(_SYNCED, SyncCategory.SYNCED),
        **dict.fromkeys(_LOCAL_ONLY, SyncCategory.LOCAL_ONLY),
    }
)


def category(table: str) -> SyncCategory:
    """Return the category of a table, refusing one nobody has placed."""
    try:
        return REGISTRY[table]
    except KeyError as error:
        message = f"The table {table} is not in the sync registry (app/sync_registry.py)"
        raise LookupError(message) from error


def unplaced(names: Iterable[str]) -> list[str]:
    """Return the tables of a model that no category names, in alphabetical order."""
    return sorted(set(names) - set(REGISTRY))


def tables_in(wanted: SyncCategory) -> tuple[str, ...]:
    """Return the tables of one category, in alphabetical order."""
    return tuple(sorted(name for name, found in REGISTRY.items() if found is wanted))


def has_sync_id(table: str) -> bool:
    """Whether the rows of a table carry a `sync_id`."""
    return category(table) is not SyncCategory.LOCAL_ONLY


__all__ = ["REGISTRY", "SyncCategory", "category", "has_sync_id", "tables_in", "unplaced"]
