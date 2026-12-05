"""supplement cards: what a tub of calcium, a D3 powder or a cuttlebone is

Revision ID: 0016
Revises: 0015

The species' advice says "give calcium twice a week" and stops there. A
keeper in the shop is looking at a shelf of tubs: with D3 or without, with
phosphorus or without, a multivitamin with retinol or with beta-carotene.
`supplement_product` holds one card per kind of product - what it is, whom
it suits, how it is given, how it is stored, what to read on the label,
what to watch out for, the sources and a drawing - the topic of the
species' advice it answers, and the groups of species it is suggested for.
Reference data with `source` and `customised`.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TOPIC = sa.Enum(
    "calcium", "d3", "multivit", "thiamine", "gut_load", name="supplementtopic", native_enum=False
)
RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)
TEXTS = ("about_i18n", "for_whom_i18n", "how_i18n", "storage_i18n", "label_i18n", "cautions_i18n")


def upgrade() -> None:
    """Add the supplement cards."""
    op.create_table(
        "supplement_product",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("topic", TOPIC, nullable=True),
        *(sa.Column(name, sa.JSON(), nullable=True) for name in TEXTS),
        sa.Column("groups", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("picture", sa.String(length=64), nullable=True),
        sa.Column("sources", sa.JSON(), nullable=True),
        sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
        sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )


def downgrade() -> None:
    """Take the supplement cards away again."""
    op.drop_table("supplement_product")
