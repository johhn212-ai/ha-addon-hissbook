"""substrate mixes: recipes for the floor, the depth per species and a drawing

Revision ID: 0015
Revises: 0014

A keeper mixing a desert floor asks how much soil and how much sand, and how
deep. `substrate_component` lists what mixes are made of (topsoil, washed
sand, clay, coco fibre, tree fern, orchid bark, sphagnum, peat, charcoal,
rotten wood, leaf litter), `substrate_mix` holds a recipe with its depth,
how it is prepared and the sources, `substrate_mix_part` the share of each
component as a range, and `species_bedding` the mix, depth and note for a
species. `substrate` gains `picture`, the drawing on its card. Reference data
with `source` and `customised`, like the substrates themselves.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)


def _row_columns() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
    ]


def _reference_columns() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
        sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        *_row_columns(),
    ]


def upgrade() -> None:
    """Add the components, the mixes, their parts and each species' layer."""
    with op.batch_alter_table("substrate", schema=None) as batch:
        batch.add_column(sa.Column("picture", sa.String(length=64), nullable=True))

    op.create_table(
        "substrate_component",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("picture", sa.String(length=64), nullable=True),
        *_reference_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "substrate_mix",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("depth_min_cm", sa.Float(), nullable=True),
        sa.Column("depth_max_cm", sa.Float(), nullable=True),
        sa.Column("prepare_i18n", sa.JSON(), nullable=True),
        sa.Column("drainage_i18n", sa.JSON(), nullable=True),
        sa.Column("suits_i18n", sa.JSON(), nullable=True),
        sa.Column("avoid_i18n", sa.JSON(), nullable=True),
        sa.Column("sources", sa.JSON(), nullable=True),
        *_reference_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "substrate_mix_part",
        sa.Column("mix_id", sa.Integer(), nullable=False),
        sa.Column("component_id", sa.Integer(), nullable=False),
        sa.Column("share_min_pct", sa.Integer(), nullable=False),
        sa.Column("share_max_pct", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        *_row_columns(),
        sa.ForeignKeyConstraint(["component_id"], ["substrate_component.id"]),
        sa.ForeignKeyConstraint(["mix_id"], ["substrate_mix.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mix_id", "component_id", name="uq_substrate_mix_part_component"),
    )
    with op.batch_alter_table("substrate_mix_part", schema=None) as batch:
        batch.create_index(batch.f("ix_substrate_mix_part_mix_id"), ["mix_id"], unique=False)
        batch.create_index(
            batch.f("ix_substrate_mix_part_component_id"), ["component_id"], unique=False
        )
    op.create_table(
        "species_bedding",
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("mix_id", sa.Integer(), nullable=True),
        sa.Column("depth_min_cm", sa.Float(), nullable=True),
        sa.Column("depth_max_cm", sa.Float(), nullable=True),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        sa.Column("sources", sa.JSON(), nullable=True),
        *_reference_columns(),
        sa.ForeignKeyConstraint(["mix_id"], ["substrate_mix.id"]),
        sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("species_bedding", schema=None) as batch:
        batch.create_index(batch.f("ix_species_bedding_species_id"), ["species_id"], unique=True)
        batch.create_index(batch.f("ix_species_bedding_mix_id"), ["mix_id"], unique=False)


def downgrade() -> None:
    """Take the mixes and the layers away again.

    The picture column is dropped in place (SQLite 3.35 and later) rather than
    by copying the table: substrate is referenced by the ratings and the parts
    of places, and a copy would have to drop the table they point at.
    """
    op.drop_table("species_bedding")
    op.drop_table("substrate_mix_part")
    op.drop_table("substrate_mix")
    op.drop_table("substrate_component")
    with op.batch_alter_table("substrate", schema=None, recreate="never") as batch:
        batch.drop_column("picture")
