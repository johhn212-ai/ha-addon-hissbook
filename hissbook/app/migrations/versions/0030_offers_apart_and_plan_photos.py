"""offers of their own, and pictures of plans and offers

Revision ID: 0030
Revises: 0029

An offer no longer has to belong to a plan: `wishlist_offer.item_id` may be
empty, and an offer says its species itself, so the offers a keeper collects
- at a show, in a group, from a breeder - are a list of their own, and only
the ones that answer a plan are tied to it. The table is rebuilt for that,
which SQLite needs to loosen a column; nothing else points at it but the
plain `chosen_offer_id` of a plan, which keeps its value.

`wishlist_photo` keeps pictures of an offer or of a plan - the seller's photos
of the belly, the head, the lineage - stored on the media share beside the
animals' own, but in a table of their own, because an animal's documents are
an animal's and every screen that lists them assumes so.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(connection: sa.Connection, table: str) -> dict[str, dict]:
    return {column["name"]: column for column in sa.inspect(connection).get_columns(table)}


def upgrade() -> None:
    """Loosen the offer from its plan, give it a species, add the pictures."""
    connection = op.get_bind()
    columns = _columns(connection, "wishlist_offer")
    if columns["item_id"]["nullable"] is False or "species_id" not in columns:
        with op.batch_alter_table("wishlist_offer", recreate="always") as batch:
            batch.alter_column("item_id", existing_type=sa.Integer(), nullable=True)
            if "species_id" not in columns:
                batch.add_column(sa.Column("species_id", sa.Integer(), nullable=True))
                batch.create_foreign_key(
                    "fk_wishlist_offer_species_id", "species", ["species_id"], ["id"]
                )
    # An offer kept under a plan before it could say its species takes the plan's.
    op.execute(
        "UPDATE wishlist_offer SET species_id = "
        "(SELECT species_id FROM wishlist_item WHERE wishlist_item.id = wishlist_offer.item_id) "
        "WHERE species_id IS NULL AND item_id IS NOT NULL"
    )
    if "wishlist_photo" not in set(sa.inspect(connection).get_table_names()):
        op.create_table(
            "wishlist_photo",
            sa.Column("item_id", sa.Integer(), nullable=True),
            sa.Column("offer_id", sa.Integer(), nullable=True),
            sa.Column("path", sa.String(length=512), nullable=False),
            sa.Column("original_name", sa.String(length=255), nullable=False),
            sa.Column("mime", sa.String(length=64), nullable=False),
            sa.Column("size", sa.Integer(), nullable=False),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.CheckConstraint(
                "(item_id IS NOT NULL) + (offer_id IS NOT NULL) = 1",
                name="ck_wishlist_photo_one_owner",
            ),
            sa.ForeignKeyConstraint(["item_id"], ["wishlist_item.id"]),
            sa.ForeignKeyConstraint(["offer_id"], ["wishlist_offer.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_wishlist_photo_item_id", "wishlist_photo", ["item_id"])
        op.create_index("ix_wishlist_photo_offer_id", "wishlist_photo", ["offer_id"])
        op.create_index("ix_wishlist_photo_sync_id", "wishlist_photo", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take the pictures away; offers without a plan cannot go back and are removed."""
    connection = op.get_bind()
    if "wishlist_photo" in set(sa.inspect(connection).get_table_names()):
        for index in sa.inspect(connection).get_indexes("wishlist_photo"):
            op.drop_index(index["name"], table_name="wishlist_photo")
        op.drop_table("wishlist_photo")
    op.execute("DELETE FROM wishlist_offer WHERE item_id IS NULL")
    with op.batch_alter_table("wishlist_offer", recreate="always") as batch:
        batch.drop_constraint("fk_wishlist_offer_species_id", type_="foreignkey")
        batch.drop_column("species_id")
        batch.alter_column("item_id", existing_type=sa.Integer(), nullable=False)
