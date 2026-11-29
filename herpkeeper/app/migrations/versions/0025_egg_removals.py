"""egg removals and clutch photos

Revision ID: 0025
Revises: 0024

`egg_removal` writes down eggs taken out of a clutch before they hatched: how
many, when, and why (infertile, slug, mould, died in the shell, other).
`document.clutch_id` lets a photo kept with the mother point at one of her
clutches. Nothing is carried over.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(connection: sa.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql(f'PRAGMA table_info("{table}")')}


def upgrade() -> None:
    """Add the removals table and the clutch of a document."""
    connection = op.get_bind()
    if "egg_removal" not in set(sa.inspect(connection).get_table_names()):
        op.create_table(
            "egg_removal",
            sa.Column("clutch_id", sa.Integer(), nullable=False),
            sa.Column("removed_on", sa.Date(), nullable=False),
            sa.Column("count", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(length=16), nullable=False),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.CheckConstraint("count >= 1", name="ck_egg_removal_count"),
            sa.CheckConstraint(
                "reason IN ('infertile', 'slug', 'mould', 'dead', 'other')",
                name="ck_egg_removal_reason",
            ),
            sa.ForeignKeyConstraint(["clutch_id"], ["clutch.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_egg_removal_clutch_id", "egg_removal", ["clutch_id"])
        op.create_index("ix_egg_removal_sync_id", "egg_removal", ["sync_id"], unique=True)
    if "clutch_id" not in _columns(connection, "document"):
        op.execute("ALTER TABLE document ADD COLUMN clutch_id INTEGER REFERENCES clutch (id)")
        op.create_index("ix_document_clutch_id", "document", ["clutch_id"])


def downgrade() -> None:
    """Take both away again."""
    connection = op.get_bind()
    if "clutch_id" in _columns(connection, "document"):
        op.drop_index("ix_document_clutch_id", table_name="document")
        op.execute("ALTER TABLE document DROP COLUMN clutch_id")
    op.drop_index("ix_egg_removal_sync_id", table_name="egg_removal")
    op.drop_index("ix_egg_removal_clutch_id", table_name="egg_removal")
    op.drop_table("egg_removal")
