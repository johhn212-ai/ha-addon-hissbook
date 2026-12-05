"""what each species eats, and what the keeper took away

Revision ID: 0007
Revises: 0006

A feed used to name its prey in words, and the form that wrote it offered the
same box to a ball python and to a leopard tortoise. Before a feed can take
anything off the stock it has to know what the animal eats, or the tortoise is
offered pinkies.

`species_diet` holds one verdict per species and group of food - staple,
occasional, treat or never - with a note in both languages. It is reference
data like the species itself, so it carries `source` and `customised` and the
seed leaves a row alone once the keeper has saved it.

`feeder_species` gets the group its animals belong to. `kind` already says how
a feeder's stock is counted; what it is to the animal eating it is a separate
question, because a mealworm is counted like a roach and eaten like a larva.

`seed_dismissal` remembers a shipped row the keeper removed - a species they
will never keep, a line of a diet they disagree with - so the seed, which adds
whatever the files name and the database lacks, does not put it back at the
next start.

Nothing is rebuilt: two new tables and one nullable column.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FOOD_GROUP = sa.Enum(
    "rodent",
    "bird",
    "insect_soft",
    "insect_hard",
    "aquatic",
    "egg",
    "greens",
    "vegetable",
    "fruit",
    "flower",
    "hay",
    "pellet",
    name="foodgroup",
    native_enum=False,
)
DIET_ROLE = sa.Enum("staple", "occasional", "treat", "never", name="dietrole", native_enum=False)
RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)


def upgrade() -> None:
    """Add the diet table and the group of every feeder."""
    op.add_column("feeder_species", sa.Column("food_group", FOOD_GROUP, nullable=True))

    op.create_table(
        "species_diet",
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("food_group", FOOD_GROUP, nullable=False),
        sa.Column("role", DIET_ROLE, nullable=False),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
        sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("species_id", "food_group", name="uq_species_diet_group"),
    )
    with op.batch_alter_table("species_diet", schema=None) as batch:
        batch.create_index(batch.f("ix_species_diet_species_id"), ["species_id"], unique=False)

    op.create_table(
        "seed_dismissal",
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("kind", "key", name="uq_seed_dismissal_kind_key"),
    )


def downgrade() -> None:
    """Take the diet, the dismissals and the feeder groups away again."""
    op.drop_table("seed_dismissal")
    op.drop_table("species_diet")
    with op.batch_alter_table("feeder_species", schema=None) as batch:
        batch.drop_column("food_group")
