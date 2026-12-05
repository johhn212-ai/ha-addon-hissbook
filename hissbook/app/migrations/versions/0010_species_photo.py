"""a photograph for each species, and who took it

Revision ID: 0010
Revises: 0009

`species.photo` names the picture shipped for a species and carries its credit:
the author, the licence and where it came from. The licences the pictures are
under ask for exactly that to be shown with them.

The column is added with plain SQL, as a nullable column needs no rebuild of
`species`, which five tables point at.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the photograph of a species."""
    op.execute("ALTER TABLE species ADD COLUMN photo JSON")


def downgrade() -> None:
    """Take the photograph of every species away again."""
    with op.batch_alter_table("species", schema=None) as batch:
        batch.drop_column("photo")
