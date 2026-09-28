"""housing rules stated as bands rather than only as factors

Revision ID: 0004
Revises: 0003

A housing rule could only be written as a multiple of the animal's length: so
many times its length by so many times its width. That is how the hobby states
the rule, but it is not how a keeper's records are kept. A weight is written
down at every feed; a length is measured once a year if at all, because
straightening a snake against a tape is a job for two people. A rule that can
only be applied to a length is a rule that answers "not known" for most of the
collection.

So a rule now also carries the band it covers — a span of weight, or of length
— and the floor that size of animal wants, in millimetres. The factors stay for
the species where the hobby really does state the rule that way, and a rule can
carry both: whichever the records can answer is used, and the larger answer
wins.

The factor columns become optional in the same step, because a rule written as
a band has no factors to give.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADDED: tuple[str, ...] = (
    "weight_from_g",
    "weight_to_g",
    "length_from_mm",
    "length_to_mm",
    "min_width_mm",
    "min_depth_mm",
)


def upgrade() -> None:
    """Add the band columns and let a rule stand without factors."""
    with op.batch_alter_table("housing_rule") as batch:
        for name in ADDED:
            batch.add_column(sa.Column(name, sa.Integer(), nullable=True))
        batch.alter_column("length_factor_tenths", existing_type=sa.Integer(), nullable=True)
        batch.alter_column("width_factor_tenths", existing_type=sa.Integer(), nullable=True)
        batch.drop_constraint("ck_housing_rule_factors", type_="check")
        batch.create_check_constraint(
            "ck_housing_rule_factors",
            "(length_factor_tenths IS NULL OR length_factor_tenths > 0)"
            " AND (width_factor_tenths IS NULL OR width_factor_tenths > 0)",
        )


def downgrade() -> None:
    """Take the bands away again, and require the factors back."""
    op.execute(
        "DELETE FROM housing_rule WHERE length_factor_tenths IS NULL OR width_factor_tenths IS NULL"
    )
    with op.batch_alter_table("housing_rule") as batch:
        batch.drop_constraint("ck_housing_rule_factors", type_="check")
        batch.create_check_constraint(
            "ck_housing_rule_factors",
            "length_factor_tenths > 0 AND width_factor_tenths > 0",
        )
        batch.alter_column("length_factor_tenths", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("width_factor_tenths", existing_type=sa.Integer(), nullable=False)
        for name in reversed(ADDED):
            batch.drop_column(name)
