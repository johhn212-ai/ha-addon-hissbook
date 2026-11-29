"""wishlist: plans that are not animals yet

Revision ID: 0026
Revises: 0025

`wishlist_item` holds a plan - an animal to buy or keep back from a clutch, a
pairing to try, an offer passed over, a piece of equipment - with its status,
season, morph options, requirements, money, the animal it is meant for and the
animal it became. `wishlist_gene` holds the genes a planned animal should
carry, as an animal's are written; `wishlist_pairing` the pairings a holdback
may come from. None of it is an animal, so none of it is counted as one.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KIND = sa.Enum(
    "purchase",
    "holdback",
    "pairing_idea",
    "rejected_candidate",
    "equipment",
    name="wishkind",
    native_enum=False,
)
STATUS = sa.Enum("idea", "planned", "done", "dropped", name="wishstatus", native_enum=False)
SEX = sa.Enum("M", "F", "U", name="sex", native_enum=False)
ZYGOSITY = sa.Enum(
    "single", "super", "visual", "het", "poss_het", name="zygosity", native_enum=False
)


def _common() -> list[sa.Column]:
    return [
        sa.Column("sync_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
    ]


def upgrade() -> None:
    """Add the plans, their genes and their pairings."""
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "wishlist_item" not in tables:
        op.create_table(
            "wishlist_item",
            sa.Column("kind", KIND, nullable=False),
            sa.Column("status", STATUS, nullable=False),
            sa.Column("species_id", sa.Integer(), nullable=True),
            sa.Column("sex", SEX, nullable=True),
            sa.Column("season_target", sa.String(length=16), nullable=True),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("morph_options", sa.JSON(), nullable=False),
            sa.Column("requirements", sa.JSON(), nullable=False),
            sa.Column("budget_czk", app.columns.Money(length=24), nullable=True),
            sa.Column("price", app.columns.Money(length=24), nullable=True),
            sa.Column("currency", sa.String(length=3), nullable=True),
            sa.Column("pair_with_id", sa.Integer(), nullable=True),
            sa.Column("purpose", sa.Text(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("result_animal_id", sa.Integer(), nullable=True),
            *_common(),
            sa.CheckConstraint(
                "currency IS NULL OR currency IN ('CZK', 'EUR')", name="ck_wishlist_currency"
            ),
            sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
            sa.ForeignKeyConstraint(["pair_with_id"], ["animal.id"]),
            sa.ForeignKeyConstraint(["result_animal_id"], ["animal.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_wishlist_item_kind", "wishlist_item", ["kind"])
        op.create_index("ix_wishlist_item_status", "wishlist_item", ["status"])
        op.create_index("ix_wishlist_item_season_target", "wishlist_item", ["season_target"])
        op.create_index("ix_wishlist_item_sync_id", "wishlist_item", ["sync_id"], unique=True)
    if "wishlist_gene" not in tables:
        op.create_table(
            "wishlist_gene",
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("gene_id", sa.Integer(), nullable=False),
            sa.Column("zygosity", ZYGOSITY, nullable=False),
            sa.Column("probability", sa.Integer(), nullable=True),
            *_common(),
            sa.CheckConstraint(
                "probability IS NULL OR (probability BETWEEN 1 AND 100)",
                name="ck_wishlist_gene_probability",
            ),
            sa.ForeignKeyConstraint(["item_id"], ["wishlist_item.id"]),
            sa.ForeignKeyConstraint(["gene_id"], ["gene.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("item_id", "gene_id", name="uq_wishlist_gene"),
        )
        op.create_index("ix_wishlist_gene_item_id", "wishlist_gene", ["item_id"])
        op.create_index("ix_wishlist_gene_sync_id", "wishlist_gene", ["sync_id"], unique=True)
    if "wishlist_pairing" not in tables:
        op.create_table(
            "wishlist_pairing",
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("pairing_id", sa.Integer(), nullable=False),
            *_common(),
            sa.ForeignKeyConstraint(["item_id"], ["wishlist_item.id"]),
            sa.ForeignKeyConstraint(["pairing_id"], ["pairing.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("item_id", "pairing_id", name="uq_wishlist_pairing"),
        )
        op.create_index("ix_wishlist_pairing_item_id", "wishlist_pairing", ["item_id"])
        op.create_index("ix_wishlist_pairing_pairing_id", "wishlist_pairing", ["pairing_id"])
        op.create_index("ix_wishlist_pairing_sync_id", "wishlist_pairing", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take the plans away again."""
    for table in ("wishlist_pairing", "wishlist_gene", "wishlist_item"):
        for index in sa.inspect(op.get_bind()).get_indexes(table):
            op.drop_index(index["name"], table_name=table)
        op.drop_table(table)
