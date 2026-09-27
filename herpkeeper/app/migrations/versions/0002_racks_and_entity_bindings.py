"""racks, rack positions and Home Assistant entity bindings

Revision ID: 0002
Revises: 0001

An enclosure used to be a flat row whose name carried the rack and the slot,
and it held five fixed Home Assistant entity columns. Both are replaced here:
a rack is its own row describing how many shelves and columns it has, an
enclosure points at its rack and its place in that grid, and an entity is
attached wherever it actually measures, which may be the whole rack, one
shelf, one column or a single box. The five old columns are carried over as
enclosure scoped bindings before they are dropped, so nothing is lost.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENTITY_BINDING = sa.table(
    "entity_binding",
    sa.column("scope", sa.String),
    sa.column("rack_id", sa.Integer),
    sa.column("shelf", sa.Integer),
    sa.column("column", sa.Integer),
    sa.column("enclosure_id", sa.Integer),
    sa.column("role", sa.String),
    sa.column("entity_id", sa.String),
    sa.column("label", sa.String),
    sa.column("created_at", sa.DateTime),
    sa.column("updated_at", sa.DateTime),
)

# The five columns an enclosure used to carry, and the role each one becomes.
CARRIED_OVER: Sequence[tuple[str, str]] = (
    ("ha_temp_entity", "temp_ambient"),
    ("ha_hum_entity", "humidity"),
    ("ha_light_entity", "light"),
    ("ha_uvb_entity", "uvb"),
    ("ha_heat_entity", "heating"),
)

RACK_POSITION_CONSISTENT = (
    '(rack_id IS NULL) = (shelf IS NULL) AND (rack_id IS NULL) = ("column" IS NULL)'
)
SHELF_POSITIVE = "shelf IS NULL OR shelf >= 1"
COLUMN_POSITIVE = '"column" IS NULL OR "column" >= 1'

BINDING_SCOPE_CONSISTENT = (
    "("
    "  scope = 'rack' AND rack_id IS NOT NULL AND shelf IS NULL"
    '  AND "column" IS NULL AND enclosure_id IS NULL'
    ") OR ("
    "  scope = 'shelf' AND rack_id IS NOT NULL AND shelf IS NOT NULL"
    '  AND "column" IS NULL AND enclosure_id IS NULL'
    ") OR ("
    "  scope = 'column' AND rack_id IS NOT NULL AND shelf IS NULL"
    '  AND "column" IS NOT NULL AND enclosure_id IS NULL'
    ") OR ("
    "  scope = 'enclosure' AND rack_id IS NULL AND shelf IS NULL"
    '  AND "column" IS NULL AND enclosure_id IS NOT NULL'
    ")"
)


def _check_referential_integrity() -> None:
    """Fail loudly if recreating a table left a dangling reference behind.

    Adding a foreign key to an existing table makes SQLite rebuild it, and a
    rebuild is where references from other tables can be lost. A silent loss
    would only surface months later as an orphaned record, so the migration
    refuses to finish instead.
    """
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return
    violations = bind.execute(sa.text("PRAGMA foreign_key_check")).fetchall()
    if violations:
        message = f"the rack migration left dangling references: {violations!r}"
        raise RuntimeError(message)


def upgrade() -> None:
    """Apply the change."""
    op.create_table(
        "rack",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("shelf_count", sa.Integer(), nullable=False),
        sa.Column("column_count", sa.Integer(), nullable=False),
        sa.Column(
            "shelf_labelling",
            sa.Enum("number", "letter", "custom", name="axislabelling", native_enum=False),
            nullable=False,
        ),
        sa.Column(
            "column_labelling",
            sa.Enum("number", "letter", "custom", name="axislabelling", native_enum=False),
            nullable=False,
        ),
        sa.Column("shelf_labels", sa.JSON(), nullable=True),
        sa.Column("column_labels", sa.JSON(), nullable=True),
        sa.Column("position_template", sa.String(length=64), nullable=False),
        sa.Column("box_model", sa.String(length=64), nullable=True),
        sa.Column("box_width_mm", sa.Integer(), nullable=True),
        sa.Column("box_depth_mm", sa.Integer(), nullable=True),
        sa.Column("box_height_mm", sa.Integer(), nullable=True),
        sa.Column("location", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint("shelf_count BETWEEN 1 AND 40", name="ck_rack_shelf_count"),
        sa.CheckConstraint("column_count BETWEEN 1 AND 20", name="ck_rack_column_count"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "entity_binding",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "scope",
            sa.Enum("enclosure", "shelf", "column", "rack", name="entityscope", native_enum=False),
            nullable=False,
        ),
        sa.Column("rack_id", sa.Integer(), nullable=True),
        sa.Column("shelf", sa.Integer(), nullable=True),
        sa.Column("column", sa.Integer(), nullable=True),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "temp_warm",
                "temp_cool",
                "temp_ambient",
                "humidity",
                "thermostat",
                "heating",
                "light",
                "uvb",
                "camera",
                "other",
                name="entityrole",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(BINDING_SCOPE_CONSISTENT, name="ck_entity_binding_scope"),
        sa.ForeignKeyConstraint(["rack_id"], ["rack.id"], name="fk_entity_binding_rack_id_rack"),
        sa.ForeignKeyConstraint(
            ["enclosure_id"], ["enclosure.id"], name="fk_entity_binding_enclosure_id_enclosure"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scope",
            "rack_id",
            "shelf",
            "column",
            "enclosure_id",
            "role",
            name="uq_entity_binding_target_role",
        ),
    )
    op.create_index(
        "ix_entity_binding_enclosure_id", "entity_binding", ["enclosure_id"], unique=False
    )
    op.create_index(
        "ix_entity_binding_rack_place",
        "entity_binding",
        ["rack_id", "shelf", "column"],
        unique=False,
    )

    _carry_entities_into_bindings()

    # Plain column additions and indexes only: no foreign key and no check
    # constraint on this table. Either would make SQLite rebuild it, and five
    # other tables point at enclosure, so a rebuild is where their references
    # get lost. The unique index below still keeps two boxes out of one slot.
    op.add_column("enclosure", sa.Column("rack_id", sa.Integer(), nullable=True))
    op.add_column("enclosure", sa.Column("shelf", sa.Integer(), nullable=True))
    op.add_column("enclosure", sa.Column("column", sa.Integer(), nullable=True))
    op.create_index("ix_enclosure_rack_id", "enclosure", ["rack_id"], unique=False)
    op.create_index(
        "uq_enclosure_rack_position", "enclosure", ["rack_id", "shelf", "column"], unique=True
    )
    _drop_carried_over_columns()

    _check_referential_integrity()


def _require_native_drop_column() -> None:
    """Refuse to run on an SQLite too old to drop a column in place."""
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return
    version = str(bind.execute(sa.text("SELECT sqlite_version()")).scalar_one())
    parts = tuple(int(part) for part in version.split(".")[:2])
    if parts < (3, 35):
        message = (
            f"SQLite {version} cannot drop a column in place, and rebuilding the "
            "enclosure table would risk the references other tables hold to it. "
            "Upgrade to SQLite 3.35 or newer and run the migration again."
        )
        raise RuntimeError(message)


def _drop_carried_over_columns() -> None:
    """Drop the five fixed entity columns now that they live as bindings."""
    _require_native_drop_column()
    bind = op.get_bind()
    for column, _role in CARRIED_OVER:
        if bind.dialect.name == "sqlite":
            # ALTER TABLE ... DROP COLUMN, so the table is not rebuilt.
            op.execute(sa.text(f"ALTER TABLE enclosure DROP COLUMN {column}"))
        else:
            op.drop_column("enclosure", column)


def _carry_entities_into_bindings() -> None:
    """Move the five fixed entity columns of every enclosure into bindings."""
    bind = op.get_bind()
    columns = ", ".join(column for column, _role in CARRIED_OVER)
    # The column names come from CARRIED_OVER above, which is a literal in this file.
    statement = sa.text(f"SELECT id, {columns} FROM enclosure")  # noqa: S608
    existing = bind.execute(statement).mappings().all()

    stamp = datetime.now(UTC).replace(tzinfo=None)
    rows = [
        {
            "scope": "enclosure",
            "rack_id": None,
            "shelf": None,
            "column": None,
            "enclosure_id": row["id"],
            "role": role,
            "entity_id": str(row[column]).strip(),
            "label": None,
            "created_at": stamp,
            "updated_at": stamp,
        }
        for row in existing
        for column, role in CARRIED_OVER
        if row[column] and str(row[column]).strip()
    ]
    if rows:
        op.bulk_insert(ENTITY_BINDING, rows)


def downgrade() -> None:
    """Undo the change."""
    for column, _role in CARRIED_OVER:
        op.add_column("enclosure", sa.Column(column, sa.String(length=128), nullable=True))
    _carry_bindings_back_into_columns()

    op.drop_index("uq_enclosure_rack_position", table_name="enclosure")
    op.drop_index("ix_enclosure_rack_id", table_name="enclosure")
    _require_native_drop_column()
    bind = op.get_bind()
    for column in ("column", "shelf", "rack_id"):
        if bind.dialect.name == "sqlite":
            op.execute(sa.text(f'ALTER TABLE enclosure DROP COLUMN "{column}"'))
        else:
            op.drop_column("enclosure", column)

    op.drop_index("ix_entity_binding_rack_place", table_name="entity_binding")
    op.drop_index("ix_entity_binding_enclosure_id", table_name="entity_binding")
    op.drop_table("entity_binding")
    op.drop_table("rack")

    _check_referential_integrity()


def _carry_bindings_back_into_columns() -> None:
    """Write enclosure scoped bindings back into the five columns they came from."""
    bind = op.get_bind()
    for column, role in CARRIED_OVER:
        bind.execute(
            sa.text(
                f"UPDATE enclosure SET {column} = ("  # noqa: S608 - column names are literals above
                "  SELECT entity_id FROM entity_binding"
                "  WHERE entity_binding.enclosure_id = enclosure.id"
                "    AND entity_binding.scope = 'enclosure'"
                "    AND entity_binding.role = :role"
                "  LIMIT 1"
                ")"
            ),
            {"role": role},
        )
