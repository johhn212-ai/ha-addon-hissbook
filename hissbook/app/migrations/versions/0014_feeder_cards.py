"""a card for each feeder species: what it is, how it is kept, what it holds

Revision ID: 0014
Revises: 0013

A feeder species was a name, a kind and a food group, and its sizes a name and
an age. The catalogue now has a card for each of some thirty feeders - mice,
rats, rabbits, crickets, locusts, roaches, larvae, flies, springtails, woodlice
and worms - so `feeder_species` gains the texts of the card per language
(`care_i18n`, `tips_i18n`, `cautions_i18n`), what 100 g of it holds
(`nutrition`), the sources and a photograph with its credit, and
`feeder_item` gains the length and weight a size spans.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SPECIES_COLUMNS = ("care_i18n", "tips_i18n", "cautions_i18n", "nutrition", "sources", "photo")
ITEM_COLUMNS = ("length_from_mm", "length_to_mm", "weight_from_g", "weight_to_g")


def upgrade() -> None:
    """Give each feeder species a card and each size its length and weight."""
    with op.batch_alter_table("feeder_species", schema=None) as batch:
        for name in SPECIES_COLUMNS:
            batch.add_column(sa.Column(name, sa.JSON(), nullable=True))
    with op.batch_alter_table("feeder_item", schema=None) as batch:
        for name in ITEM_COLUMNS:
            batch.add_column(sa.Column(name, sa.Double(), nullable=True))


def downgrade() -> None:
    """Take the cards away again.

    The columns are dropped in place (SQLite 3.35 and later) rather than by
    copying the table: feeder_species is referenced by the sizes and the
    colonies, and a copy would have to drop the table they point at.
    """
    with op.batch_alter_table("feeder_item", schema=None, recreate="never") as batch:
        for name in reversed(ITEM_COLUMNS):
            batch.drop_column(name)
    with op.batch_alter_table("feeder_species", schema=None, recreate="never") as batch:
        for name in reversed(SPECIES_COLUMNS):
            batch.drop_column(name)
