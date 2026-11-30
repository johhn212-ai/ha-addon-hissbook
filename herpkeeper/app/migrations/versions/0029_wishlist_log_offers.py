"""plans: a log, offers, priority, a decision day, closing, a season budget

Revision ID: 0029
Revises: 0028

`wishlist_item` gains a priority, the day a decision is due, when and why it
was closed, and the expense and offer it came true with. `wishlist_note` is
the plan's dated log - notes, contacts, offers, decisions, and the moves the
add-on writes itself. `wishlist_offer` holds the animals or things offered for
a plan, with a verdict each, so a passed-over offer lives under the plan it
was offered for. `wishlist_season` holds what a season may cost.

Existing plans keep everything they had: no priority (read as want), no day,
not closed. A plan already done or dropped is given no closing day, because
nobody knows it.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTE_KIND = sa.Enum(
    "note", "contact", "offer", "decision", "status", name="wishnotekind", native_enum=False
)
OFFER_STATUS = sa.Enum("open", "chosen", "rejected", name="wishofferstatus", native_enum=False)
SEX = sa.Enum("M", "F", "U", name="sex", native_enum=False)

ITEM_COLUMNS: tuple[tuple[str, str], ...] = (
    ("priority", "VARCHAR(7)"),
    ("decide_by", "DATE"),
    ("closed_on", "DATE"),
    ("close_reason", "TEXT"),
    ("expense_id", "INTEGER"),
    ("chosen_offer_id", "INTEGER"),
)


def _common() -> list[sa.Column]:
    return [
        sa.Column("sync_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
    ]


def _columns(connection: sa.Connection) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql('PRAGMA table_info("wishlist_item")')}


def upgrade() -> None:
    """Add the log, the offers, the season budget and the new plan columns."""
    connection = op.get_bind()
    present = _columns(connection)
    for name, kind in ITEM_COLUMNS:
        if name not in present:
            op.execute(f"ALTER TABLE wishlist_item ADD COLUMN {name} {kind}")
    tables = set(sa.inspect(connection).get_table_names())
    if "wishlist_note" not in tables:
        op.create_table(
            "wishlist_note",
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("kind", NOTE_KIND, nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            *_common(),
            sa.ForeignKeyConstraint(["item_id"], ["wishlist_item.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_wishlist_note_item_id", "wishlist_note", ["item_id"])
        op.create_index("ix_wishlist_note_sync_id", "wishlist_note", ["sync_id"], unique=True)
    if "wishlist_offer" not in tables:
        op.create_table(
            "wishlist_offer",
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("seller", sa.String(length=120), nullable=True),
            sa.Column("sex", SEX, nullable=True),
            sa.Column("price", app.columns.Money(length=24), nullable=True),
            sa.Column("currency", sa.String(length=3), nullable=True),
            sa.Column("url", sa.String(length=500), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("status", OFFER_STATUS, nullable=False),
            sa.Column("reason", sa.Text(), nullable=True),
            *_common(),
            sa.CheckConstraint(
                "currency IS NULL OR currency IN ('CZK', 'EUR')",
                name="ck_wishlist_offer_currency",
            ),
            sa.ForeignKeyConstraint(["item_id"], ["wishlist_item.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_wishlist_offer_item_id", "wishlist_offer", ["item_id"])
        op.create_index("ix_wishlist_offer_sync_id", "wishlist_offer", ["sync_id"], unique=True)
    if "wishlist_season" not in tables:
        op.create_table(
            "wishlist_season",
            sa.Column("season", sa.String(length=16), nullable=False),
            sa.Column("budget_czk", app.columns.Money(length=24), nullable=True),
            *_common(),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("season", name="uq_wishlist_season_season"),
        )
        op.create_index("ix_wishlist_season_sync_id", "wishlist_season", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take them away again."""
    connection = op.get_bind()
    tables = set(sa.inspect(connection).get_table_names())
    for table in ("wishlist_season", "wishlist_offer", "wishlist_note"):
        if table in tables:
            for index in sa.inspect(connection).get_indexes(table):
                op.drop_index(index["name"], table_name=table)
            op.drop_table(table)
    present = _columns(connection)
    for name, _kind in reversed(ITEM_COLUMNS):
        if name in present:
            op.execute(f"ALTER TABLE wishlist_item DROP COLUMN {name}")
