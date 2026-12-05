"""feeder colonies: the breeding group and notes

Revision ID: 0031
Revises: 0030

`colony_breeders` keeps the breeding group of a colony - how many males,
females and unsexed adults - as dated entries, the newest of which is the
group today, so the history of a mouse colony (a male swapped, two females
kept back from a litter) is not lost by writing the new one. `colony.notes`
keeps what a keeper wants to remember about the bin itself.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the breeding group and the notes."""
    connection = op.get_bind()
    columns = {column["name"] for column in sa.inspect(connection).get_columns("colony")}
    if "notes" not in columns:
        op.execute("ALTER TABLE colony ADD COLUMN notes TEXT")
    if "colony_breeders" not in set(sa.inspect(connection).get_table_names()):
        op.create_table(
            "colony_breeders",
            sa.Column("colony_id", sa.Integer(), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("males", sa.Integer(), nullable=False),
            sa.Column("females", sa.Integer(), nullable=False),
            sa.Column("unsexed", sa.Integer(), nullable=False),
            sa.Column("litter_id", sa.Integer(), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.CheckConstraint(
                "males >= 0 AND females >= 0 AND unsexed >= 0",
                name="ck_colony_breeders_counts",
            ),
            sa.ForeignKeyConstraint(["colony_id"], ["colony.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_colony_breeders_colony_id", "colony_breeders", ["colony_id"])
        op.create_index("ix_colony_breeders_sync_id", "colony_breeders", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take them away again."""
    connection = op.get_bind()
    if "colony_breeders" in set(sa.inspect(connection).get_table_names()):
        op.drop_index("ix_colony_breeders_sync_id", table_name="colony_breeders")
        op.drop_index("ix_colony_breeders_colony_id", table_name="colony_breeders")
        op.drop_table("colony_breeders")
    columns = {column["name"] for column in sa.inspect(connection).get_columns("colony")}
    if "notes" in columns:
        op.execute("ALTER TABLE colony DROP COLUMN notes")
