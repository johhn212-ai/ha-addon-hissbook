"""aliases of genes, and where the genetics of a gene is disputed

Revision ID: 0020
Revises: 0019

A gene is sold under more than one name - Black Axanthic is Axanthic (TSK),
Bell Line DG is Desert Ghost of the Bell line - and the catalogue has carried
those names since 3.0.0 without the add-on reading them. `gene_alias` holds
them, one row per name, so that the picker of an animal's genes finds a gene
by what the seller wrote. `folded` is the name as it is compared (case,
accents and punctuation left out); a live alias is unique by it within its
species, which a partial index holds, so that a withdrawn alias can give its
name to another gene in a later edition.

A gene also gets `dispute_i18n` and `dispute_sources`: what is in doubt about
the gene itself, such as whether Desert Ghost is one gene or several, and
where that was read.

Nothing is carried over: the aliases are the catalogue's, and the seed brings
them on the start that follows.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)
GENE_COLUMNS: Final[tuple[str, ...]] = ("dispute_i18n JSON", "dispute_sources JSON")


def _columns(connection: sa.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql(f'PRAGMA table_info("{table}")')}


def _tables(connection: sa.Connection) -> set[str]:
    return {
        row[0]
        for row in connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'")
    }


def upgrade() -> None:
    """Add the aliases and the dispute of a gene."""
    connection = op.get_bind()
    # SQLite commits DDL before any data is written, so each step checks what
    # a failed earlier run left behind and the revision can run again.
    if "gene_alias" not in _tables(connection):
        op.create_table(
            "gene_alias",
            sa.Column("species_id", sa.Integer(), nullable=False),
            sa.Column("gene_id", sa.Integer(), nullable=False),
            sa.Column("line_id", sa.Integer(), nullable=True),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("folded", sa.String(length=64), nullable=False),
            sa.Column("sources", sa.JSON(), nullable=True),
            sa.Column("deprecated", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
            sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("catalog_key", sa.String(length=96), nullable=True),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
            sa.ForeignKeyConstraint(["gene_id"], ["gene.id"]),
            sa.ForeignKeyConstraint(["line_id"], ["gene_line.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    op.execute("CREATE INDEX IF NOT EXISTS ix_gene_alias_species_id ON gene_alias (species_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_gene_alias_gene_id ON gene_alias (gene_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_gene_alias_line_id ON gene_alias (line_id)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_gene_alias_sync_id ON gene_alias (sync_id)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_gene_alias_catalog_key ON gene_alias (catalog_key)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_gene_alias_folded ON gene_alias"
        " (species_id, folded) WHERE deprecated = 0"
    )
    present = _columns(connection, "gene")
    for definition in GENE_COLUMNS:
        if definition.split(" ", 1)[0] not in present:
            op.execute(f"ALTER TABLE gene ADD COLUMN {definition}")


def downgrade() -> None:
    """Drop the aliases and the dispute; the genes and the animals stay as they are."""
    connection = op.get_bind()
    if "gene_alias" in _tables(connection):
        op.drop_table("gene_alias")
    present = _columns(connection, "gene")
    for definition in GENE_COLUMNS:
        column = definition.split(" ", 1)[0]
        if column in present:
            op.execute(f"ALTER TABLE gene DROP COLUMN {column}")
