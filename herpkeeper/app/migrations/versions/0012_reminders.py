"""reminders about nothing in particular, and notifications sent once

Revision ID: 0012
Revises: 0011

A reminder the keeper writes may be about an animal, a place, or nothing at
all - the vet on Thursday is about the whole collection. The first schema
demanded exactly one subject; it now allows at most one. SQLite cannot change
a check constraint in place, so the table is copied into a new one; nothing
ever wrote to it before this version, but the copy keeps whatever is there.

`sent_notice` remembers what has gone out, one row per key, so a notification
goes once.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    "id, created_at, updated_at, animal_id, enclosure_id, kind, due_at, repeat_days, "
    "done_at, notified_at, note"
)
KINDS = ("feed", "weigh", "uvb_change", "hatch", "low_stock", "cricket_batch_age", "custom")


def _reminder_table(name: str, check: sa.CheckConstraint) -> None:
    op.create_table(
        name,
        sa.Column("animal_id", sa.Integer(), nullable=True),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(*KINDS, name="reminderkind", native_enum=False),
            nullable=False,
        ),
        sa.Column("due_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("repeat_days", sa.Integer(), nullable=True),
        sa.Column("done_at", app.columns.UtcDateTime(), nullable=True),
        sa.Column("notified_at", app.columns.UtcDateTime(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        check,
        sa.ForeignKeyConstraint(["animal_id"], ["animal.id"]),
        sa.ForeignKeyConstraint(["enclosure_id"], ["enclosure.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def _swap(check: sa.CheckConstraint, rows: str) -> None:
    _reminder_table("reminder_new", check)
    op.execute(
        f"INSERT INTO reminder_new ({COLUMNS}) SELECT {COLUMNS} FROM reminder {rows}"  # noqa: S608
    )
    op.drop_index("ix_reminder_due_at", table_name="reminder")
    op.drop_table("reminder")
    op.rename_table("reminder_new", "reminder")
    op.create_index("ix_reminder_due_at", "reminder", ["due_at"], unique=False)


def upgrade() -> None:
    """Let a reminder have no subject, and remember what was sent."""
    _swap(
        sa.CheckConstraint(
            "animal_id IS NULL OR enclosure_id IS NULL", name="ck_reminder_one_subject_at_most"
        ),
        "",
    )
    op.create_table(
        "sent_notice",
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("sent_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_sent_notice_key"),
    )
    op.create_index("ix_sent_notice_sent_at", "sent_notice", ["sent_at"], unique=False)


def downgrade() -> None:
    """Go back to one subject per reminder; a reminder about nothing cannot stay."""
    op.drop_index("ix_sent_notice_sent_at", table_name="sent_notice")
    op.drop_table("sent_notice")
    _swap(
        sa.CheckConstraint(
            "(animal_id IS NULL) <> (enclosure_id IS NULL)", name="ck_reminder_single_subject"
        ),
        "WHERE (animal_id IS NULL) <> (enclosure_id IS NULL)",
    )
