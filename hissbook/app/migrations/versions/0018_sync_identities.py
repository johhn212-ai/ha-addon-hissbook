"""identities that hold beyond one database: catalogue keys and sync ids

Revision ID: 0018
Revises: 0017

Two installs number their rows independently, so the integer `id` cannot tell
whether a row here and a row on another device are the same. This gives every
table but the purely local ones a `sync_id`, a UUID kept for good, and every
table of the catalogue a `catalog_key`, the key of the record in the catalogue
files, which the seed now finds rows by instead of by their names.

The rows that came from the catalogue get their keys here, worked out from the
codes and names they were shipped under; the rule is the one the catalogue
files follow (app/catalogue_keys.py), written out again below so that this
revision keeps meaning the same thing whatever the files say later. A row with
a key gets the sync id derived from it, the same in every install; every other
row gets a random one.

SQLite takes a new column in place but not a NOT NULL on an existing one, so
each table is built anew once the column is filled: the original definition
read from the schema with the one column made NOT NULL, the rows copied, the
old table dropped and the new one renamed, its indexes recreated. Foreign keys
are switched off for the migration and checked at the end (see env.py).

Going back drops the columns in place; SQLite drops a column that no index and
no constraint names without rebuilding the table.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Sequence
from typing import Final

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOGGER: Final[logging.Logger] = logging.getLogger("alembic.runtime.migration")

SYNC_NAMESPACE: Final[uuid.UUID] = uuid.UUID("6f1c2a7e-4b8d-5e93-a1f0-3c7d9e2b5a14")
BATCH: Final[int] = 500
NEW_TABLE: Final[str] = "_rebuild_0018"

CATALOG: Final[tuple[str, ...]] = (
    "climate_target",
    "feeder_item",
    "feeder_species",
    "gene",
    "gene_line",
    "gene_line_compatible",
    "housing_rule",
    "named_combo",
    "plant",
    "species",
    "species_bedding",
    "species_diet",
    "species_plant",
    "species_substrate",
    "species_supplement",
    "substrate",
    "substrate_component",
    "substrate_mix",
    "substrate_mix_part",
    "supplement_product",
)
SYNCED: Final[tuple[str, ...]] = (
    "animal",
    "animal_gene",
    "box_model",
    "cabinet",
    "circuit",
    "clutch",
    "colony",
    "compartment",
    "document",
    "enclosure",
    "event",
    "expense",
    "housing_template",
    "litter",
    "maintenance_item",
    "maintenance_log",
    "pairing",
    "pairing_event",
    "placement",
    "rack",
    "rack_column",
    "reminder",
    "room",
    "sale",
    "seed_dismissal",
    "stock_movement",
)

# The kinds of a dismissed shipped row whose key joined two codes with a colon;
# a catalogue key joins them with a dot.
JOINED_DISMISSALS: Final[tuple[str, ...]] = (
    "species_diet",
    "species_plant",
    "species_substrate",
    "species_supplement",
)

# (table, query giving id and the key of every row that came from the catalogue)
_CODED: Final[tuple[str, ...]] = (
    "species",
    "feeder_species",
    "substrate",
    "substrate_component",
    "substrate_mix",
    "supplement_product",
    "plant",
)
KEY_QUERIES: Final[dict[str, str]] = {
    **{
        table: f"SELECT id, code FROM {table} WHERE source = 'builtin'"  # noqa: S608
        for table in _CODED
    },
    "housing_rule": (
        "SELECT r.id, s.code || '.' || r.code FROM housing_rule r"
        " JOIN species s ON s.id = r.species_id WHERE r.source = 'builtin'"
    ),
    "feeder_item": (
        "SELECT i.id, f.code || '.' || i.size_code FROM feeder_item i"
        " JOIN feeder_species f ON f.id = i.species_id WHERE i.source = 'builtin'"
    ),
    "climate_target": (
        "SELECT t.id, s.code || '.' || t.role || '.' || t.season FROM climate_target t"
        " JOIN species s ON s.id = t.species_id"
        " WHERE t.enclosure_id IS NULL AND s.source = 'builtin'"
    ),
    "species_diet": (
        "SELECT d.id, s.code || '.' || d.food_group FROM species_diet d"
        " JOIN species s ON s.id = d.species_id WHERE d.source = 'builtin'"
    ),
    "species_substrate": (
        "SELECT x.id, s.code || '.' || u.code FROM species_substrate x"
        " JOIN species s ON s.id = x.species_id JOIN substrate u ON u.id = x.substrate_id"
        " WHERE x.source = 'builtin'"
    ),
    "species_plant": (
        "SELECT x.id, s.code || '.' || p.code FROM species_plant x"
        " JOIN species s ON s.id = x.species_id JOIN plant p ON p.id = x.plant_id"
        " WHERE x.source = 'builtin'"
    ),
    "species_supplement": (
        "SELECT x.id, s.code || '.' || x.topic FROM species_supplement x"
        " JOIN species s ON s.id = x.species_id WHERE x.source = 'builtin'"
    ),
    "species_bedding": (
        "SELECT b.id, s.code FROM species_bedding b"
        " JOIN species s ON s.id = b.species_id WHERE b.source = 'builtin'"
    ),
    "substrate_mix_part": (
        "SELECT x.id, m.code || '.' || c.code FROM substrate_mix_part x"
        " JOIN substrate_mix m ON m.id = x.mix_id"
        " JOIN substrate_component c ON c.id = x.component_id WHERE m.source = 'builtin'"
    ),
}


def _slug(name: str) -> str:
    """Spell a shipped name as the code the catalogue gave it."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _named_keys(connection: sa.Connection) -> dict[str, list[tuple[int, str]]]:
    """Work out the keys of the genes, their lines and what joins them, from their names."""
    genes = {
        gene_id: f"{species}.{_slug(name)}"
        for gene_id, species, name in connection.exec_driver_sql(
            "SELECT g.id, s.code, g.name FROM gene g JOIN species s ON s.id = g.species_id"
        )
    }
    builtin_genes = {
        gene_id
        for (gene_id,) in connection.exec_driver_sql("SELECT id FROM gene WHERE source = 'builtin'")
    }
    lines = {
        line_id: (gene_id, _slug(name))
        for line_id, gene_id, name in connection.exec_driver_sql(
            "SELECT id, gene_id, name FROM gene_line"
        )
    }
    found: dict[str, list[tuple[int, str]]] = {
        "gene": [(gene_id, genes[gene_id]) for gene_id in sorted(builtin_genes)],
        "gene_line": [
            (line_id, f"{genes[lines[line_id][0]]}.{lines[line_id][1]}")
            for (line_id,) in connection.exec_driver_sql(
                "SELECT id FROM gene_line WHERE source = 'builtin' ORDER BY id"
            )
        ],
        "gene_line_compatible": [],
        "named_combo": [],
    }
    for pair_id, first, second in connection.exec_driver_sql(
        "SELECT id, line_a_id, line_b_id FROM gene_line_compatible"
        " WHERE source = 'builtin' ORDER BY id"
    ):
        gene_id, code_a = lines[first]
        _, code_b = lines[second]
        low, high = sorted((code_a, code_b))
        found["gene_line_compatible"].append((pair_id, f"{genes[gene_id]}.{low}.{high}"))
    for combo_id, first, second in connection.exec_driver_sql(
        "SELECT id, gene_a_id, gene_b_id FROM named_combo WHERE source = 'builtin' ORDER BY id"
    ):
        species = genes[first].split(".", 1)[0]
        low, high = sorted((genes[first].split(".", 1)[1], genes[second].split(".", 1)[1]))
        found["named_combo"].append((combo_id, f"{species}.{low}.{high}"))
    return found


def _assign_keys(connection: sa.Connection, table: str, rows: list[tuple[int, str]]) -> None:
    """Write the keys, the first row to claim one keeping it if two ever would."""
    taken: set[str] = set()
    chosen: list[dict[str, object]] = []
    for row_id, key in sorted(rows):
        if key in taken:
            _LOGGER.warning(
                "Two rows of %s would share the key %s; row %s keeps none", table, key, row_id
            )
            continue
        taken.add(key)
        chosen.append({"id": row_id, "key": key})
    statement = sa.text(f"UPDATE {table} SET catalog_key = :key WHERE id = :id")  # noqa: S608
    for start in range(0, len(chosen), BATCH):
        connection.execute(statement, chosen[start : start + BATCH])


def _assign_sync_ids(connection: sa.Connection, table: str, *, catalog: bool) -> None:
    """Give every row its sync id: derived from its key where it has one, random otherwise."""
    query = (
        f"SELECT id, catalog_key FROM {table}"  # noqa: S608
        if catalog
        else f"SELECT id, NULL FROM {table}"  # noqa: S608
    )
    values = [
        {
            "id": row_id,
            "sync_id": str(
                uuid.uuid5(SYNC_NAMESPACE, f"{table}:{key}") if key is not None else uuid.uuid4()
            ),
        }
        for row_id, key in connection.exec_driver_sql(query)
    ]
    statement = sa.text(f"UPDATE {table} SET sync_id = :sync_id WHERE id = :id")  # noqa: S608
    for start in range(0, len(values), BATCH):
        connection.execute(statement, values[start : start + BATCH])


def _rebuild_not_null(connection: sa.Connection, table: str) -> None:
    """Build a table anew with `sync_id` NOT NULL, keeping everything else as it was."""
    definition = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).scalar_one()
    indexes = [
        sql
        for (sql,) in connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ?"
            " AND sql IS NOT NULL",
            (table,),
        )
    ]
    renamed, count = re.subn(
        r'^CREATE TABLE\s+(?:"[^"]+"|\w+)', f'CREATE TABLE "{NEW_TABLE}"', definition, count=1
    )
    if count != 1:
        message = f"Cannot read the definition of {table}: {definition[:80]}"
        raise RuntimeError(message)
    column = "sync_id VARCHAR(36)"
    position = renamed.rfind(column)
    if position < 0:
        message = f"The definition of {table} has no {column}"
        raise RuntimeError(message)
    end = position + len(column)
    if renamed[end:].lstrip().startswith("NOT NULL"):
        return
    rebuilt = f"{renamed[:end]} NOT NULL{renamed[end:]}"
    op.execute(f'DROP TABLE IF EXISTS "{NEW_TABLE}"')
    op.execute(rebuilt)
    op.execute(f'INSERT INTO "{NEW_TABLE}" SELECT * FROM "{table}"')  # noqa: S608
    op.execute(f'DROP TABLE "{table}"')
    op.execute(f'ALTER TABLE "{NEW_TABLE}" RENAME TO "{table}"')
    for sql in indexes:
        op.execute(sql)


def _add_column(connection: sa.Connection, table: str, definition: str) -> None:
    name = definition.split(" ", 1)[0]
    present = {row[1] for row in connection.exec_driver_sql(f'PRAGMA table_info("{table}")')}
    if name not in present:
        op.execute(f'ALTER TABLE "{table}" ADD COLUMN {definition}')


def upgrade() -> None:
    """Add the identities, fill them, and make the sync id required and unique."""
    connection = op.get_bind()
    # A run that failed after the columns went in leaves them behind, because
    # SQLite commits the first statements of a migration before any data is
    # written; adding only what is missing lets the next start finish the job.
    for table in (*CATALOG, *SYNCED):
        _add_column(connection, table, "sync_id VARCHAR(36)")
    for table in CATALOG:
        _add_column(connection, table, "catalog_key VARCHAR(96)")

    named = _named_keys(connection)
    for table in CATALOG:
        if table in KEY_QUERIES:
            rows = [
                (int(row_id), str(key))
                for row_id, key in connection.exec_driver_sql(KEY_QUERIES[table])
            ]
        else:
            rows = named[table]
        _assign_keys(connection, table, rows)

    for table in CATALOG:
        _assign_sync_ids(connection, table, catalog=True)
    for table in SYNCED:
        _assign_sync_ids(connection, table, catalog=False)

    for table in (*CATALOG, *SYNCED):
        _rebuild_not_null(connection, table)
        op.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS "ix_{table}_sync_id" ON "{table}" (sync_id)')
    for table in CATALOG:
        op.execute(
            f'CREATE UNIQUE INDEX IF NOT EXISTS "ix_{table}_catalog_key" ON "{table}" (catalog_key)'
        )

    for kind in JOINED_DISMISSALS:
        op.execute(
            sa.text(
                "UPDATE seed_dismissal SET key = replace(key, ':', '.') WHERE kind = :kind"
            ).bindparams(kind=kind)
        )


def downgrade() -> None:
    """Drop the identities in place and spell the dismissals the old way."""
    for kind in JOINED_DISMISSALS:
        op.execute(
            sa.text(
                "UPDATE seed_dismissal SET key = replace(key, '.', ':') WHERE kind = :kind"
            ).bindparams(kind=kind)
        )
    for table in CATALOG:
        op.drop_index(f"ix_{table}_catalog_key", table_name=table)
        op.execute(f'ALTER TABLE "{table}" DROP COLUMN catalog_key')
    for table in (*CATALOG, *SYNCED):
        op.drop_index(f"ix_{table}_sync_id", table_name=table)
        op.execute(f'ALTER TABLE "{table}" DROP COLUMN sync_id')
