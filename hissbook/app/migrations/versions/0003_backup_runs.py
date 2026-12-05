"""a record of every backup attempt

Revision ID: 0003
Revises: 0002

Everything a keeper records lives in one file inside the add-on. It is now
copied out to the storage share every night, and this table keeps what happened
each time: when, where to, how large, how many old copies were cleared out, and
the error if there was one.

The failures are the reason the table exists. A share that is not mounted or a
NAS that has gone to sleep leaves no trace of its own, so without this a
collection can go unbacked for a fortnight and look exactly like one that is
safe. The panel reads the last row and says which it is.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table the nightly backup writes to."""
    op.create_table(
        "backup_run",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("started_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("finished_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("path", sa.String(length=512), nullable=True),
        sa.Column("bytes_written", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("removed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_backup_run_started", "backup_run", ["started_at"])


def downgrade() -> None:
    """Drop the table again; the backups on the share are untouched."""
    op.drop_index("ix_backup_run_started", table_name="backup_run")
    op.drop_table("backup_run")
