"""lines of a gene: which strain an animal is, and which strains are one locus

Revision ID: 0017
Revises: 0016

A keeper buying a Desert Ghost is buying a name that several breeding projects
share. Whether two such animals can make a visual depends on whether their
lines are the same gene, and the other recessives that came in several lines,
the axanthics, are not: crossing two lines gives only double hets. The price
of the question is a clutch.

`gene_line` is the strains of one gene, `gene_line_compatible` the pairs of
them known to be one locus, and `gene.line_group` the hobby name that ties the
genes and lines together, so that a pairing of two axanthics can be told from a
pairing of one. `animal_gene` says which line an animal is and whether the
keeper has it on paper or from a test. Reference data with `source` and
`customised`, like the genes.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONFIDENCE = sa.Enum("high", "medium", "low", name="confidence", native_enum=False)
RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)


def upgrade() -> None:
    """Add the lines and what refers to them."""
    op.create_table(
        "gene_line",
        sa.Column("gene_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("note_i18n", sa.JSON(), nullable=True),
        sa.Column("sources", sa.JSON(), nullable=True),
        sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
        sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["gene_id"], ["gene.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gene_id", "name", name="uq_gene_line_name"),
    )
    op.create_index("ix_gene_line_gene_id", "gene_line", ["gene_id"])
    op.create_table(
        "gene_line_compatible",
        sa.Column("line_a_id", sa.Integer(), nullable=False),
        sa.Column("line_b_id", sa.Integer(), nullable=False),
        sa.Column("confidence", CONFIDENCE, nullable=False, server_default="medium"),
        sa.Column("sources", sa.JSON(), nullable=True),
        sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
        sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["line_a_id"], ["gene_line.id"]),
        sa.ForeignKeyConstraint(["line_b_id"], ["gene_line.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("line_a_id", "line_b_id", name="uq_gene_line_compatible_pair"),
        sa.CheckConstraint("line_a_id < line_b_id", name="ck_gene_line_compatible_order"),
    )
    op.create_index("ix_gene_line_compatible_line_a_id", "gene_line_compatible", ["line_a_id"])
    op.create_index("ix_gene_line_compatible_line_b_id", "gene_line_compatible", ["line_b_id"])

    # Added in place: SQLite takes a column with a default of null, or a
    # constant, without rebuilding a table that other tables point at.
    op.execute("ALTER TABLE gene ADD COLUMN line_group VARCHAR(32)")
    op.create_index("ix_gene_line_group", "gene", ["line_group"])
    op.execute("ALTER TABLE animal_gene ADD COLUMN line_id INTEGER REFERENCES gene_line (id)")
    op.execute("ALTER TABLE animal_gene ADD COLUMN line_verified BOOLEAN NOT NULL DEFAULT 0")
    op.create_index("ix_animal_gene_line_id", "animal_gene", ["line_id"])


def downgrade() -> None:
    """Take the lines away again; what an animal's genes said stays."""
    op.drop_index("ix_animal_gene_line_id", table_name="animal_gene")
    with op.batch_alter_table("animal_gene", schema=None) as batch:
        batch.drop_column("line_verified")
        batch.drop_column("line_id")
    op.drop_index("ix_gene_line_group", table_name="gene")
    # Not a batch: rebuilding `gene` would drop a table that the other tables
    # point at, and that fails with foreign keys on. The column is plain and
    # its index is gone, so SQLite can drop it where it is.
    op.execute("ALTER TABLE gene DROP COLUMN line_group")
    op.drop_table("gene_line_compatible")
    op.drop_table("gene_line")
