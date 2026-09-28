"""substrates, what each species makes of them, and which one a place has

Revision ID: 0008
Revises: 0007

A keeper puts pine shavings in a box because the shop had them, and nothing
said that pine is on every care sheet's list of things to avoid. `substrate`
is the catalogue of what a floor can be covered with, with a verdict of its own
where one holds for every species - cedar and pine are harmful to all of them.
`species_substrate` is what one species makes of one substrate where that is
known. Both are reference data with `source` and `customised`, like the diet.

`maintenance_item.substrate_id` says which substrate a `substrate` part is, so
the place it is fitted to can be judged against the animals living on it.

The column is added with plain SQL. SQLite allows a new column to reference
another table as long as it defaults to nothing, which this one does; Alembic
would otherwise want to rebuild `maintenance_item`, which `maintenance_log`
points at.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RATING = sa.Enum("recommended", "usable", "never", name="substraterating", native_enum=False)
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
    """Add the substrate catalogue, the verdicts, and the substrate of a part."""
    op.create_table(
        "substrate",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("default_rating", RATING, nullable=True),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        *_reference_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "species_substrate",
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("substrate_id", sa.Integer(), nullable=False),
        sa.Column("rating", RATING, nullable=False),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        *_reference_columns(),
        sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
        sa.ForeignKeyConstraint(["substrate_id"], ["substrate.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("species_id", "substrate_id", name="uq_species_substrate_pair"),
    )
    with op.batch_alter_table("species_substrate", schema=None) as batch:
        batch.create_index(batch.f("ix_species_substrate_species_id"), ["species_id"], unique=False)
        batch.create_index(
            batch.f("ix_species_substrate_substrate_id"), ["substrate_id"], unique=False
        )
    op.execute(
        "ALTER TABLE maintenance_item ADD COLUMN substrate_id INTEGER REFERENCES substrate (id)"
    )


def downgrade() -> None:
    """Take the substrates away again, and the substrate of every part."""
    with op.batch_alter_table("maintenance_item", schema=None) as batch:
        batch.drop_column("substrate_id")
    op.drop_table("species_substrate")
    op.drop_table("substrate")
