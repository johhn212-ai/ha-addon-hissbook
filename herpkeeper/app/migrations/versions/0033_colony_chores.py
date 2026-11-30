"""feeder colonies: chores and when they were done

Revision ID: 0033
Revises: 0032

`colony_chore` is what a keeper does to a feeder colony again and again -
feeding the feeders, water or gel, cleaning, fresh bedding - with how often;
`colony_chore_log` is each time one was done. What falls due is worked out
from the two, never stored.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS = ("feed", "water", "clean", "bedding", "other")


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    """Add the chores and their log."""
    if "colony_chore" not in _tables():
        op.create_table(
            "colony_chore",
            sa.Column("colony_id", sa.Integer(), nullable=False),
            sa.Column(
                "kind", sa.Enum(*_KINDS, name="colonychorekind", native_enum=False), nullable=False
            ),
            sa.Column("label", sa.String(length=64), nullable=True),
            sa.Column("every_days", sa.Integer(), nullable=True),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.CheckConstraint(
                "every_days IS NULL OR (every_days >= 1 AND every_days <= 365)",
                name="ck_colony_chore_every_days",
            ),
            sa.ForeignKeyConstraint(["colony_id"], ["colony.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_colony_chore_colony_id", "colony_chore", ["colony_id"])
        op.create_index("ix_colony_chore_sync_id", "colony_chore", ["sync_id"], unique=True)
    if "colony_chore_log" not in _tables():
        op.create_table(
            "colony_chore_log",
            sa.Column("chore_id", sa.Integer(), nullable=False),
            sa.Column("done_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("user", sa.String(length=128), nullable=True),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.ForeignKeyConstraint(["chore_id"], ["colony_chore.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_colony_chore_log_chore_id", "colony_chore_log", ["chore_id"])
        op.create_index("ix_colony_chore_log_done_at", "colony_chore_log", ["done_at"])
        op.create_index("ix_colony_chore_log_sync_id", "colony_chore_log", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take them away again."""
    if "colony_chore_log" in _tables():
        op.drop_index("ix_colony_chore_log_sync_id", table_name="colony_chore_log")
        op.drop_index("ix_colony_chore_log_done_at", table_name="colony_chore_log")
        op.drop_index("ix_colony_chore_log_chore_id", table_name="colony_chore_log")
        op.drop_table("colony_chore_log")
    if "colony_chore" in _tables():
        op.drop_index("ix_colony_chore_sync_id", table_name="colony_chore")
        op.drop_index("ix_colony_chore_colony_id", table_name="colony_chore")
        op.drop_table("colony_chore")
