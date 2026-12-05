"""quarantine: a stretch of time an animal is kept apart

Revision ID: 0022
Revises: 0021

Until now a quarantine was only a kind of place and a reason for a move. It
gets a table of its own: when it started, how long it was meant to last, when
it actually ended, and why. Nothing is carried over: a move "to quarantine"
says where the animal went, not for how long.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the quarantine table."""
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "quarantine" in tables:
        return
    op.create_table(
        "quarantine",
        sa.Column("animal_id", sa.Integer(), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("planned_days", sa.Integer(), nullable=True),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column("reason", sa.String(length=128), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("sync_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "ended_on IS NULL OR ended_on >= started_on", name="ck_quarantine_ends_after_start"
        ),
        sa.CheckConstraint(
            "planned_days IS NULL OR planned_days > 0", name="ck_quarantine_planned_days"
        ),
        sa.ForeignKeyConstraint(["animal_id"], ["animal.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_quarantine_animal_id", "quarantine", ["animal_id"])
    op.create_index("ix_quarantine_sync_id", "quarantine", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take the quarantine table away again."""
    op.drop_index("ix_quarantine_sync_id", table_name="quarantine")
    op.drop_index("ix_quarantine_animal_id", table_name="quarantine")
    op.drop_table("quarantine")
