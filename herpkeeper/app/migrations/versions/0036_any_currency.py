"""prices of plans and offers in any currency, not only crowns and euros

Revision ID: 0036
Revises: 0035

Plans and offers could be priced in CZK or EUR, because the add-on was kept in
Czechia. Out in the world the keeper's own currency is the add-on option, and an
animal may be bought in another. The check now asks only for a three-letter
code; which codes a form offers is the application's business.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES: tuple[tuple[str, str], ...] = (
    ("wishlist_item", "ck_wishlist_currency"),
    ("wishlist_offer", "ck_wishlist_offer_currency"),
)
ANY: str = "currency IS NULL OR length(currency) = 3"
OLD: str = "currency IS NULL OR currency IN ('CZK', 'EUR')"


def _checks(table: str) -> set[str]:
    return {
        str(check.get("name"))
        for check in sa.inspect(op.get_bind()).get_check_constraints(table)
        if check.get("name")
    }


def upgrade() -> None:
    """Let a price be in any three-letter currency."""
    for table, name in TABLES:
        with op.batch_alter_table(table, recreate="always") as batch:
            if name in _checks(table):
                batch.drop_constraint(name, type_="check")
            batch.create_check_constraint(name, ANY)


def downgrade() -> None:
    """Back to crowns and euros; a price in anything else loses its currency."""
    for table, name in TABLES:
        op.execute(
            sa.text(f"UPDATE {table} SET currency = NULL WHERE currency NOT IN ('CZK', 'EUR')")  # noqa: S608
        )
        with op.batch_alter_table(table, recreate="always") as batch:
            if name in _checks(table):
                batch.drop_constraint(name, type_="check")
            batch.create_check_constraint(name, OLD)
