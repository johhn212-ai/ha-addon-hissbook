"""parts as pieces: brand, model, power, warranty and spares on the shelf

Revision ID: 0024
Revises: 0023

A part that wears out was a kind, a label and an interval. It gets what the
box says - `brand`, `model`, `power_w` - and the two things that decide what to
do when it fails: `warranty_until` and `spare_count`, how many of the same are
waiting on the shelf. A part due soon with no spare is one to order now.
Existing parts get none of it and no spares.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS: Final[tuple[str, ...]] = (
    "brand VARCHAR(64)",
    "model VARCHAR(64)",
    "power_w INTEGER",
    "warranty_until DATE",
    "spare_count INTEGER NOT NULL DEFAULT 0",
)


def _columns(connection: sa.Connection) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql('PRAGMA table_info("maintenance_item")')}


def upgrade() -> None:
    """Add the details of the piece to every part."""
    connection = op.get_bind()
    for definition in COLUMNS:
        if definition.split(" ", 1)[0] not in _columns(connection):
            op.execute(f"ALTER TABLE maintenance_item ADD COLUMN {definition}")


def downgrade() -> None:
    """Drop them again; the parts stay."""
    connection = op.get_bind()
    for definition in COLUMNS:
        column = definition.split(" ", 1)[0]
        if column in _columns(connection):
            op.execute(f"ALTER TABLE maintenance_item DROP COLUMN {column}")
