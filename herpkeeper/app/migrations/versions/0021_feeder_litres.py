"""feeders by the litre: pieces in a litre, the volume and total of a movement

Revision ID: 0021
Revises: 0020

Crickets are bought by the litre. `feeder_item.per_litre` is roughly how many
of a size fill one, so a form can take half a litre and the stock can say how
much of a box is left; the stock itself stays a count. The seed fills it on the
start that follows, for the sizes the catalogue gives a figure for.

A movement gets `volume_ml`, what the keeper wrote down when it was entered by
volume, and `price_total`, what the whole batch cost. A price each is kept to
two decimal places, which a litre of crickets at 395 divided by a thousand
cannot survive.

Nothing is carried over: every existing movement was entered by the piece.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS: Final[tuple[tuple[str, str], ...]] = (
    ("feeder_item", "per_litre INTEGER"),
    ("stock_movement", "price_total VARCHAR(24)"),
    ("stock_movement", "volume_ml INTEGER"),
)


def _columns(connection: sa.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql(f'PRAGMA table_info("{table}")')}


def upgrade() -> None:
    """Add the litre of a size and the volume and total of a movement."""
    connection = op.get_bind()
    # Each column is checked first, so a run that stopped halfway can run again.
    for table, definition in COLUMNS:
        if definition.split(" ", 1)[0] not in _columns(connection, table):
            op.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def downgrade() -> None:
    """Drop the three columns; the counts and prices each stay as they are."""
    connection = op.get_bind()
    for table, definition in COLUMNS:
        column = definition.split(" ", 1)[0]
        if column in _columns(connection, table):
            op.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
