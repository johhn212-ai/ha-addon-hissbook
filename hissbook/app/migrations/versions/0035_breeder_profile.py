"""the breeder: name, contacts and logo for the documents and the panel

Revision ID: 0035
Revises: 0034

`breeder_profile` is one row: who keeps the collection, how to reach them, and
their logo as a PNG, printed on the certificate, the record card, the labels,
the price list and the panel itself.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the profile."""
    if "breeder_profile" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "breeder_profile",
        sa.Column("name", sa.String(length=128), nullable=True),
        sa.Column("tagline", sa.String(length=128), nullable=True),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("email", sa.String(length=128), nullable=True),
        sa.Column("web", sa.String(length=256), nullable=True),
        sa.Column("place", sa.String(length=128), nullable=True),
        sa.Column("logo_png", sa.LargeBinary(), nullable=True),
        sa.Column("sync_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_breeder_profile_sync_id", "breeder_profile", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take it away again."""
    if "breeder_profile" in set(sa.inspect(op.get_bind()).get_table_names()):
        op.drop_index("ix_breeder_profile_sync_id", table_name="breeder_profile")
        op.drop_table("breeder_profile")
