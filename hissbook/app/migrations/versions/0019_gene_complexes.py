"""allelic complexes and reported genotype issues as reference data

Revision ID: 0019
Revises: 0018

Until now a gene named its complex in a free-text column, so a typo split a
locus in two and the calculator quietly crossed two alleles as two genes. The
complex is now a row of its own, `gene_complex`, that a gene points at, with
the name the hobby gives any two of its alleles (BEL). What breeders report
about a genotype - Super Spider not hatching, Spider with Champagne, a female
Desert - moves from three columns of the gene (`wobble`, `super_wobble`,
`warning_i18n`), which could not say "two copies" of one gene together with
"one copy" of another, to `combo_warning`. A gene also gets who first produced
it, when, its sources and whether it is withdrawn; a named combination gets
its sources.

The complexes the genes named are carried over as rows. One the catalogue
ships keeps the key the catalogue gives it, so the seed finds it; the names
below are the catalogue's, written out so that this revision keeps meaning the
same thing whatever the files say later. What the three warning columns said
of a gene the keeper wrote is kept as reported issues of that gene; for the
shipped genes the catalogue brings its own.

Powerball was shipped as a gene of its own, which it is not: it is two copies
of Spotnose. An animal recorded as Powerball is recorded as Super Spotnose
instead, so that the calculator crosses it right. Going back does not undo
that, because a Super Spotnose may as well have been entered as one.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Sequence
from typing import Final

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYNC_NAMESPACE: Final[uuid.UUID] = uuid.UUID("6f1c2a7e-4b8d-5e93-a1f0-3c7d9e2b5a14")
CONFIDENCE = sa.Enum("high", "medium", "low", name="confidence", native_enum=False)
RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)
ISSUE = sa.Enum(
    "lethal", "defect", "wobble", "fertility", "note", name="genotypeissue", native_enum=False
)
ISSUE_ZYGOSITY = sa.Enum(
    "single", "super", "visual", "any", name="issuezygosity", native_enum=False
)
SEX = sa.Enum("M", "F", "U", name="sex", native_enum=False)

# The code each complex the genes named has in the catalogue. Woma, Hidden
# Gene Woma and Powerball were shipped in a complex of their own; they are
# alleles of Spider.
COMPLEX_CODES: Final[dict[str, str]] = {"8ball": "eight_ball", "woma": "spider"}
GENE_COLUMNS_ADDED: Final[tuple[str, ...]] = (
    "complex_id INTEGER REFERENCES gene_complex (id)",
    "produced_by VARCHAR(128)",
    "produced_year INTEGER",
    "sources JSON",
    "deprecated BOOLEAN NOT NULL DEFAULT 0",
)
GENE_COLUMNS_DROPPED: Final[tuple[str, ...]] = ("complex", "wobble", "super_wobble", "warning_i18n")
POWERBALL: Final[str] = "python_regius.powerball"
SPOTNOSE: Final[str] = "python_regius.spotnose"


def _columns(connection: sa.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql(f'PRAGMA table_info("{table}")')}


def _tables(connection: sa.Connection) -> set[str]:
    return {
        row[0]
        for row in connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'")
    }


def _code(text: str) -> str:
    """Spell a complex the way the catalogue keys it."""
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return COMPLEX_CODES.get(slug, slug)


def _sync_id(table: str, key: str | None) -> str:
    return str(uuid.uuid5(SYNC_NAMESPACE, f"{table}:{key}") if key else uuid.uuid4())


def _create_tables(connection: sa.Connection) -> None:
    present = _tables(connection)
    if "gene_complex" not in present:
        op.create_table(
            "gene_complex",
            sa.Column("species_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("locus", sa.String(length=32), nullable=True),
            sa.Column("pair_name", sa.String(length=64), nullable=True),
            sa.Column(
                "pair_includes_super", sa.Boolean(), nullable=False, server_default=sa.text("0")
            ),
            sa.Column("note_i18n", sa.JSON(), nullable=True),
            sa.Column("sources", sa.JSON(), nullable=True),
            sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
            sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("catalog_key", sa.String(length=96), nullable=True),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("species_id", "name", name="uq_gene_complex_name"),
        )
        op.create_index("ix_gene_complex_species_id", "gene_complex", ["species_id"])
        op.create_index("ix_gene_complex_sync_id", "gene_complex", ["sync_id"], unique=True)
        op.create_index("ix_gene_complex_catalog_key", "gene_complex", ["catalog_key"], unique=True)
    if "combo_warning" not in present:
        op.create_table(
            "combo_warning",
            sa.Column("species_id", sa.Integer(), nullable=False),
            sa.Column("kind", ISSUE, nullable=False),
            sa.Column("gene_a_id", sa.Integer(), nullable=False),
            sa.Column("zygosity_a", ISSUE_ZYGOSITY, nullable=False),
            sa.Column("gene_b_id", sa.Integer(), nullable=True),
            sa.Column("zygosity_b", ISSUE_ZYGOSITY, nullable=True),
            sa.Column("sex", SEX, nullable=True),
            sa.Column("text_i18n", sa.JSON(), nullable=False),
            sa.Column("confidence", CONFIDENCE, nullable=False, server_default="medium"),
            sa.Column("sources", sa.JSON(), nullable=True),
            sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own"),
            sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("catalog_key", sa.String(length=96), nullable=True),
            sa.Column("sync_id", sa.String(length=36), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
            sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
            sa.ForeignKeyConstraint(["species_id"], ["species.id"]),
            sa.ForeignKeyConstraint(["gene_a_id"], ["gene.id"]),
            sa.ForeignKeyConstraint(["gene_b_id"], ["gene.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(
                "(gene_b_id IS NULL) = (zygosity_b IS NULL)", name="ck_combo_warning_second_gene"
            ),
            sa.CheckConstraint("sex IS NULL OR sex IN ('M', 'F')", name="ck_combo_warning_sex"),
        )
        op.create_index("ix_combo_warning_species_id", "combo_warning", ["species_id"])
        op.create_index("ix_combo_warning_gene_a_id", "combo_warning", ["gene_a_id"])
        op.create_index("ix_combo_warning_gene_b_id", "combo_warning", ["gene_b_id"])
        op.create_index("ix_combo_warning_sync_id", "combo_warning", ["sync_id"], unique=True)
        op.create_index(
            "ix_combo_warning_catalog_key", "combo_warning", ["catalog_key"], unique=True
        )


def _add_columns(connection: sa.Connection) -> None:
    present = _columns(connection, "gene")
    for definition in GENE_COLUMNS_ADDED:
        if definition.split(" ", 1)[0] not in present:
            op.execute(f"ALTER TABLE gene ADD COLUMN {definition}")
    op.execute("CREATE INDEX IF NOT EXISTS ix_gene_complex_id ON gene (complex_id)")
    if "sources" not in _columns(connection, "named_combo"):
        op.execute("ALTER TABLE named_combo ADD COLUMN sources JSON")


def _carry_complexes(connection: sa.Connection) -> None:
    """Turn the complex each gene named into a row, and point the gene at it."""
    genes = connection.exec_driver_sql(
        "SELECT g.id, g.species_id, s.code, g.complex, g.source = 'builtin' AND NOT g.customised"
        " FROM gene g JOIN species s ON s.id = g.species_id"
        " WHERE g.complex IS NOT NULL AND trim(g.complex) <> '' AND g.complex_id IS NULL"
    ).all()
    shipped = {(species_id, _code(text)) for _, species_id, _, text, builtin in genes if builtin}
    made: dict[tuple[int, str], int] = {}
    for gene_id, species_id, species_code, text, _ in genes:
        code = _code(text)
        complex_id = made.get((species_id, code))
        if complex_id is None:
            key = f"{species_code}.{code}" if (species_id, code) in shipped else None
            complex_id = connection.exec_driver_sql(
                "SELECT id FROM gene_complex WHERE species_id = ? AND (catalog_key = ? OR name = ?)",
                (species_id, key, code),
            ).scalar()
            if complex_id is None:
                connection.exec_driver_sql(
                    "INSERT INTO gene_complex (species_id, name, pair_includes_super, source,"
                    " customised, catalog_key, sync_id, created_at, updated_at)"
                    " VALUES (?, ?, 0, ?, 0, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (
                        species_id,
                        code,
                        "builtin" if key else "own",
                        key,
                        _sync_id("gene_complex", key),
                    ),
                )
                complex_id = connection.exec_driver_sql("SELECT last_insert_rowid()").scalar()
            made[(species_id, code)] = int(complex_id)
        connection.exec_driver_sql(
            "UPDATE gene SET complex_id = ? WHERE id = ?", (made[(species_id, code)], gene_id)
        )


def _carry_warnings(connection: sa.Connection) -> None:
    """Keep what the warning columns said of a gene the keeper wrote, as reported issues."""
    rows = connection.exec_driver_sql(
        "SELECT id, species_id, wobble, super_wobble, warning_i18n FROM gene"
        " WHERE NOT (source = 'builtin' AND NOT customised)"
    ).all()
    for gene_id, species_id, wobble, super_wobble, warning in rows:
        issues: list[tuple[str, str, dict[str, str]]] = []
        if wobble:
            issues.append(
                (
                    "wobble",
                    "any",
                    {
                        "en": "Linked to a neurological wobble.",
                        "cs": "Spojený s neurologickým wobblem.",
                    },
                )
            )
        if super_wobble:
            issues.append(
                (
                    "wobble",
                    "super",
                    {
                        "en": "The super form is linked to a neurological wobble.",
                        "cs": "Superforma je spojená s neurologickým wobblem.",
                    },
                )
            )
        text = json.loads(warning) if isinstance(warning, str) else warning
        if isinstance(text, dict) and any(text.values()):
            issues.append(("note", "any", {str(k): str(v) for k, v in text.items() if v}))
        for kind, zygosity, said in issues:
            connection.exec_driver_sql(
                "INSERT INTO combo_warning (species_id, kind, gene_a_id, zygosity_a, text_i18n,"
                " confidence, source, customised, sync_id, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, 'medium', 'own', 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (species_id, kind, gene_id, zygosity, json.dumps(said), _sync_id("", None)),
            )


def _powerball_is_super_spotnose(connection: sa.Connection) -> None:
    """Record every Powerball as what it is, two copies of Spotnose."""
    powerball = connection.exec_driver_sql(
        "SELECT id FROM gene WHERE catalog_key = ?", (POWERBALL,)
    ).scalar()
    spotnose = connection.exec_driver_sql(
        "SELECT id FROM gene WHERE catalog_key = ?", (SPOTNOSE,)
    ).scalar()
    if powerball is None or spotnose is None:
        return
    for row_id, animal_id in connection.exec_driver_sql(
        "SELECT id, animal_id FROM animal_gene WHERE gene_id = ?", (powerball,)
    ).all():
        held = connection.exec_driver_sql(
            "SELECT id FROM animal_gene WHERE animal_id = ? AND gene_id = ?", (animal_id, spotnose)
        ).scalar()
        if held is not None:
            connection.exec_driver_sql(
                "UPDATE animal_gene SET zygosity = 'super', probability = NULL, line_id = NULL,"
                " updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (held,),
            )
            connection.exec_driver_sql("DELETE FROM animal_gene WHERE id = ?", (row_id,))
        else:
            connection.exec_driver_sql(
                "UPDATE animal_gene SET gene_id = ?, zygosity = 'super', probability = NULL,"
                " line_id = NULL, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (spotnose, row_id),
            )


def _drop_old_columns(connection: sa.Connection) -> None:
    op.execute("DROP INDEX IF EXISTS ix_gene_complex")
    present = _columns(connection, "gene")
    for column in GENE_COLUMNS_DROPPED:
        if column in present:
            op.execute(f"ALTER TABLE gene DROP COLUMN {column}")


def upgrade() -> None:
    """Add the complexes and the reported issues, and move what the genes said into them."""
    connection = op.get_bind()
    # SQLite commits the first statements of a migration before any data is
    # written, so each step checks what a failed earlier run left behind.
    _create_tables(connection)
    _add_columns(connection)
    if "complex" in _columns(connection, "gene"):
        _carry_complexes(connection)
        _carry_warnings(connection)
    _powerball_is_super_spotnose(connection)
    _drop_old_columns(connection)


def _restore_columns(connection: sa.Connection) -> None:
    present = _columns(connection, "gene")
    for definition in (
        "complex VARCHAR(32)",
        "wobble BOOLEAN NOT NULL DEFAULT 0",
        "super_wobble BOOLEAN NOT NULL DEFAULT 0",
        "warning_i18n JSON",
    ):
        if definition.split(" ", 1)[0] not in present:
            op.execute(f"ALTER TABLE gene ADD COLUMN {definition}")
    op.execute("CREATE INDEX IF NOT EXISTS ix_gene_complex ON gene (complex)")


def _complex_text(key: str | None, name: str) -> str:
    """Spell a complex the way the free-text column did: the code, or the name."""
    if key:
        return key.rsplit(".", 1)[-1]
    return name[:32]


def _restore_values(connection: sa.Connection) -> None:
    for gene_id, key, name in connection.exec_driver_sql(
        "SELECT g.id, c.catalog_key, c.name FROM gene g JOIN gene_complex c ON c.id = g.complex_id"
    ).all():
        connection.exec_driver_sql(
            "UPDATE gene SET complex = ? WHERE id = ?", (_complex_text(key, name), gene_id)
        )
    warnings: dict[int, list[tuple[str, str, dict[str, str]]]] = {}
    for gene_id, kind, zygosity, said in connection.exec_driver_sql(
        "SELECT gene_a_id, kind, zygosity_a, text_i18n FROM combo_warning WHERE gene_b_id IS NULL"
        " ORDER BY id"
    ).all():
        text = json.loads(said) if isinstance(said, str) else said
        warnings.setdefault(gene_id, []).append((kind, zygosity, text or {}))
    for gene_id, issues in warnings.items():
        wobble = any(k == "wobble" and z in {"single", "any"} for k, z, _ in issues)
        super_wobble = any(k == "wobble" and z == "super" for k, z, _ in issues)
        joined: dict[str, str] = {}
        for kind, _, text in issues:
            if kind == "wobble":
                continue
            for language, value in text.items():
                joined[language] = f"{joined[language]} {value}" if language in joined else value
        connection.exec_driver_sql(
            "UPDATE gene SET wobble = ?, super_wobble = ?, warning_i18n = ? WHERE id = ?",
            (int(wobble), int(super_wobble), json.dumps(joined) if joined else None, gene_id),
        )


def downgrade() -> None:
    """Put the free-text complex and the warning columns back, and drop what replaced them."""
    connection = op.get_bind()
    _restore_columns(connection)
    _restore_values(connection)
    op.drop_index("ix_gene_complex_id", table_name="gene")
    # The complex column is a foreign key, which SQLite cannot drop in place;
    # the table is built anew, with foreign keys off for the migration.
    with op.batch_alter_table("gene", schema=None) as batch:
        batch.drop_column("deprecated")
        batch.drop_column("sources")
        batch.drop_column("produced_year")
        batch.drop_column("produced_by")
        batch.drop_column("complex_id")
    op.execute("ALTER TABLE named_combo DROP COLUMN sources")
    op.drop_table("combo_warning")
    op.drop_table("gene_complex")
