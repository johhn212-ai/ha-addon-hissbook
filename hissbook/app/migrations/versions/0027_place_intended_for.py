"""places meant for adults or for the young

Revision ID: 0027
Revises: 0026

`enclosure.intended_for` says whether a place is meant for an adult or for a
young animal, or is left unsaid. A season's capacity counts only the places
meant for adults, so a rack of hatchling tubs no longer reads as forty free
places for breeders. Existing places are left unsaid.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(connection: sa.Connection) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql('PRAGMA table_info("enclosure")')}


def upgrade() -> None:
    """Add who a place is meant for."""
    if "intended_for" not in _columns(op.get_bind()):
        op.execute("ALTER TABLE enclosure ADD COLUMN intended_for VARCHAR(8)")


def downgrade() -> None:
    """Drop it again."""
    if "intended_for" in _columns(op.get_bind()):
        op.execute("ALTER TABLE enclosure DROP COLUMN intended_for")
