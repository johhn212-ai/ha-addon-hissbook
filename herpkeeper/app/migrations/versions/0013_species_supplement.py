"""supplements: what each species is given of calcium, D3 and the rest

Revision ID: 0013
Revises: 0012

The care sheet said "dust with calcium" in a sentence; how often, for a
hatchling or a gravid female, with or without UVB, was left to the keeper to
dig out. `species_supplement` holds one row per species and topic - calcium,
vitamin D3, a multivitamin, thiamine, gut-loading - with the advice (give,
not needed, depends), how it is given, how often by stage of life, and the
sources it was read in. Reference data with `source` and `customised`, like
the diet, the substrates and the plants.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TOPIC = sa.Enum(
    "calcium", "d3", "multivit", "thiamine", "gut_load", name="supplementtopic", native_enum=False
)
ADVICE = sa.Enum("give", "not_needed", "depends", name="supplementadvice", native_enum=False)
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
    """Add each species' advice on supplements."""
    op.create_table(
        "species_supplement",
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("topic", TOPIC, nullable=False),
        sa.Column("advice", ADVICE, nullable=False),
        sa.Column("how_i18n", sa.JSON(), nullable=True),
        sa.Column("young_i18n", sa.JSON(), nullable=True),
        sa.Column("adult_i18n", sa.JSON(), nullable=True),
        sa.Column("breeding_i18n", sa.JSON(), nullable=True),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        sa.Column("sources", sa.JSON(), nullable=True),
        *_reference_columns(),
        sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("species_id", "topic", name="uq_species_supplement_topic"),
    )
    with op.batch_alter_table("species_supplement", schema=None) as batch:
        batch.create_index(
            batch.f("ix_species_supplement_species_id"), ["species_id"], unique=False
        )


def downgrade() -> None:
    """Take the supplement advice away again."""
    op.drop_table("species_supplement")
