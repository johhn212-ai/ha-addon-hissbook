"""the shop: a price list, sales as one order, and what a colony costs

Revision ID: 0034
Revises: 0033

`feeder_price` is what a size sells for, a piece. `stock_movement.sale_ref`
ties together the movements of one sale - several sizes, several litters and
bins - so a sale is shown and taken back as one. `expense.colony_id` is the
feeder colony money went on, for a colony's card to set its costs against
its sales.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    """Add the price list, the sale reference and a colony on an expense."""
    if "sale_ref" not in _columns("stock_movement"):
        op.execute("ALTER TABLE stock_movement ADD COLUMN sale_ref VARCHAR(36)")
    if "ix_stock_movement_sale_ref" not in _indexes("stock_movement"):
        op.create_index("ix_stock_movement_sale_ref", "stock_movement", ["sale_ref"])
    if "colony_id" not in _columns("expense"):
        op.execute("ALTER TABLE expense ADD COLUMN colony_id INTEGER REFERENCES colony (id)")
    if "ix_expense_colony_id" not in _indexes("expense"):
        op.create_index("ix_expense_colony_id", "expense", ["colony_id"])
    if "feeder_price" not in set(sa.inspect(op.get_bind()).get_table_names()):
        op.create_table(
            "feeder_price",
            sa.Column("feeder_item_id", sa.Integer(), nullable=False),
            sa.Column("price", app.columns.Money(length=24), nullable=False),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.CheckConstraint("price >= 0", name="ck_feeder_price_not_negative"),
            sa.ForeignKeyConstraint(["feeder_item_id"], ["feeder_item.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("feeder_item_id"),
        )
        op.create_index("ix_feeder_price_sync_id", "feeder_price", ["sync_id"], unique=True)


def downgrade() -> None:
    """Take them away again."""
    if "feeder_price" in set(sa.inspect(op.get_bind()).get_table_names()):
        op.drop_index("ix_feeder_price_sync_id", table_name="feeder_price")
        op.drop_table("feeder_price")
    if "ix_expense_colony_id" in _indexes("expense"):
        op.drop_index("ix_expense_colony_id", table_name="expense")
    if "colony_id" in _columns("expense"):
        with op.batch_alter_table("expense") as batch:
            batch.drop_column("colony_id")
    if "ix_stock_movement_sale_ref" in _indexes("stock_movement"):
        op.drop_index("ix_stock_movement_sale_ref", table_name="stock_movement")
    if "sale_ref" in _columns("stock_movement"):
        op.execute("ALTER TABLE stock_movement DROP COLUMN sale_ref")
