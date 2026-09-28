"""plants, and what each species makes of them

Revision ID: 0009
Revises: 0008

A menu says a tortoise eats weeds and flowers; it does not say which. `plant`
is the catalogue of what a keeper picks for an animal - dandelion, plantain,
hibiscus - and of what has to be kept out of an outdoor pen, with `toxic` on
the plants that harm whatever eats them. `species_plant` is what one species
makes of one plant, on the scale the plant databases keepers use: feed freely,
in moderation, sparingly, never. Both are reference data with `source` and
`customised`, like the diet and the substrates.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0009"
down_revision: str | None = "0008"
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
VERDICT = sa.Enum(
    "freely", "moderation", "sparingly", "never", name="plantverdict", native_enum=False
)
RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)


def _reference_columns() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
        sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
    ]


def upgrade() -> None:
    """Add the plant catalogue and each species' verdict on a plant."""
    op.create_table(
        "plant",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("latin", sa.String(length=96), nullable=True),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("food_group", FOOD_GROUP, nullable=False),
        sa.Column("parts_i18n", sa.JSON(), nullable=True),
        sa.Column("toxic", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        sa.Column("sources", sa.JSON(), nullable=True),
        *_reference_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "species_plant",
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("plant_id", sa.Integer(), nullable=False),
        sa.Column("verdict", VERDICT, nullable=False),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        *_reference_columns(),
        sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
        sa.ForeignKeyConstraint(["plant_id"], ["plant.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("species_id", "plant_id", name="uq_species_plant_pair"),
    )
    with op.batch_alter_table("species_plant", schema=None) as batch:
        batch.create_index(batch.f("ix_species_plant_species_id"), ["species_id"], unique=False)
        batch.create_index(batch.f("ix_species_plant_plant_id"), ["plant_id"], unique=False)


def downgrade() -> None:
    """Take the plants away again."""
    op.drop_table("species_plant")
    op.drop_table("plant")
