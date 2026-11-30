"""animals: the day an animal arrived

Revision ID: 0032
Revises: 0031

`animal.acquired_date` is the day the animal came into the collection, beside
the day it hatched: a bought animal hatched elsewhere a year before. Empty for
the animals already kept; one bred here needs none.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("animal")}


def upgrade() -> None:
    """Add the arrival day."""
    if "acquired_date" not in _columns():
        op.execute("ALTER TABLE animal ADD COLUMN acquired_date DATE")


def downgrade() -> None:
    """Take it away again."""
    if "acquired_date" in _columns():
        op.execute("ALTER TABLE animal DROP COLUMN acquired_date")
