"""a photograph for each plant, and who took it

Revision ID: 0011
Revises: 0010

`plant.photo` names the picture shipped for a plant and carries its credit, as
`species.photo` does. For a poisonous plant the picture is how a keeper tells
it apart in a pen.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the photograph of a plant."""
    op.execute("ALTER TABLE plant ADD COLUMN photo JSON")


def downgrade() -> None:
    """Take the photograph of every plant away again."""
    with op.batch_alter_table("plant", schema=None) as batch:
        batch.drop_column("photo")
