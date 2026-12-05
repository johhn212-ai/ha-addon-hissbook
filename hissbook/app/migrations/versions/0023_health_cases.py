"""health cases: something wrong, followed from the first sign to the end

Revision ID: 0023
Revises: 0022

A health event was one line: a symptom and what was done. `health_case` holds
the whole story of one problem - opened, closed, with an outcome - with
`health_entry` for each step (observation, vet visit, treatment, dose given,
check) and `medication` for each course of a medicine with its dose, how often
and until when, from which the doses due are worked out. Existing health
events stay as they are.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _common() -> list[sa.Column]:
    return [
        sa.Column("sync_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
    ]


def upgrade() -> None:
    """Add cases, their medication and their entries."""
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "health_case" not in tables:
        op.create_table(
            "health_case",
            sa.Column("animal_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("opened_on", sa.Date(), nullable=False),
            sa.Column("closed_on", sa.Date(), nullable=True),
            sa.Column("outcome", sa.String(length=200), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            *_common(),
            sa.CheckConstraint(
                "closed_on IS NULL OR closed_on >= opened_on",
                name="ck_health_case_closes_after_open",
            ),
            sa.ForeignKeyConstraint(["animal_id"], ["animal.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_health_case_animal_id", "health_case", ["animal_id"])
        op.create_index("ix_health_case_sync_id", "health_case", ["sync_id"], unique=True)
    if "medication" not in tables:
        op.create_table(
            "medication",
            sa.Column("case_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("dose", sa.String(length=64), nullable=True),
            sa.Column("every_days", sa.Integer(), nullable=False),
            sa.Column("first_on", sa.Date(), nullable=False),
            sa.Column("last_on", sa.Date(), nullable=True),
            sa.Column("stopped_on", sa.Date(), nullable=True),
            *_common(),
            sa.CheckConstraint("every_days >= 1", name="ck_medication_every_days"),
            sa.CheckConstraint(
                "last_on IS NULL OR last_on >= first_on", name="ck_medication_ends_after_start"
            ),
            sa.ForeignKeyConstraint(["case_id"], ["health_case.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_medication_case_id", "medication", ["case_id"])
        op.create_index("ix_medication_sync_id", "medication", ["sync_id"], unique=True)
    if "health_entry" not in tables:
        op.create_table(
            "health_entry",
            sa.Column("case_id", sa.Integer(), nullable=False),
            sa.Column("medication_id", sa.Integer(), nullable=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("kind", sa.String(length=16), nullable=False),
            sa.Column("text", sa.Text(), nullable=True),
            sa.Column("user", sa.String(length=128), nullable=True),
            *_common(),
            sa.CheckConstraint(
                "kind IN ('observation', 'vet', 'treatment', 'dose', 'check')",
                name="ck_health_entry_kind",
            ),
            sa.ForeignKeyConstraint(["case_id"], ["health_case.id"]),
            sa.ForeignKeyConstraint(["medication_id"], ["medication.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_health_entry_case_id", "health_entry", ["case_id"])
        op.create_index("ix_health_entry_medication_id", "health_entry", ["medication_id"])
        op.create_index("ix_health_entry_case_day", "health_entry", ["case_id", "day"])
        op.create_index("ix_health_entry_sync_id", "health_entry", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take cases, medication and entries away again."""
    for table in ("health_entry", "medication", "health_case"):
        for index in sa.inspect(op.get_bind()).get_indexes(table):
            op.drop_index(index["name"], table_name=table)
        op.drop_table(table)
