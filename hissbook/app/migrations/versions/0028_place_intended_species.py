"""places meant for one species

Revision ID: 0028
Revises: 0027

`enclosure.intended_species_id` says which species a place is meant for. Once
any place says it, a season's capacity in Plans is counted per species, so a
terrarium kept for a bearded dragon or a tortoise no longer reads as a free
place for a python. Existing places are left unsaid. A plain integer with no
foreign key, as every other reference on this table: adding one to an existing
SQLite table means rebuilding it.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(connection: sa.Connection) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql('PRAGMA table_info("enclosure")')}


def upgrade() -> None:
    """Add the species a place is meant for."""
    if "intended_species_id" not in _columns(op.get_bind()):
        op.execute("ALTER TABLE enclosure ADD COLUMN intended_species_id INTEGER")


def downgrade() -> None:
    """Drop it again."""
    if "intended_species_id" in _columns(op.get_bind()):
        op.execute("ALTER TABLE enclosure DROP COLUMN intended_species_id")
