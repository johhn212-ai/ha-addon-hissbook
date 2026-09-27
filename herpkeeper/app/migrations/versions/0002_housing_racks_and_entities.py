"""rooms, cabinets, compartments, racks and Home Assistant entity bindings

Revision ID: 0002
Revises: 0001

An enclosure used to be a flat row whose name carried the rack and the slot,
and it held five fixed Home Assistant entity columns. Neither survives a second
keeper. A name cannot be drawn, moved or counted, five columns do not cover a
probe that measures a whole shelf, and two of three cabinets in a real flat are
not racks at all: they mix a terrarium, an incubator, a column of tubs and a
compartment full of wiring.

What replaces it, measured in millimetres throughout:

* room — so a reading true for everything in it is recorded once;
* cabinet — the outer box, with its panels and plinth;
* compartment — one opening in a cabinet, placed and sized, holding either an
  enclosure, a rack, or nothing that keeps animals;
* rack — a grid of boxes with a shelf pitch, whose columns live in
  rack_column, because one rack often mixes two box models side by side;
* entity_binding — an entity attached at whichever of those levels it actually
  measures.

The five old columns are carried over as enclosure scoped bindings before they
are dropped, so nothing is lost. They are dropped in place rather than by
rebuilding the table: five other tables point at enclosure and a rebuild is
where their references get lost.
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
    sa.column("room_id", sa.Integer),
    sa.column("cabinet_id", sa.Integer),
    sa.column("compartment_id", sa.Integer),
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

AXIS_LABELLING = sa.Enum("number", "letter", "custom", name="axislabelling", native_enum=False)
COMPARTMENT_KIND = sa.Enum(
    "terrarium",
    "rack",
    "incubator",
    "technical",
    "storage",
    "wardrobe",
    "drawers",
    "appliance",
    "empty",
    name="compartmentkind",
    native_enum=False,
)
ENTITY_SCOPE = sa.Enum(
    "enclosure",
    "shelf",
    "column",
    "rack",
    "compartment",
    "cabinet",
    "room",
    name="entityscope",
    native_enum=False,
)
ENTITY_ROLE = sa.Enum(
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
)

BINDING_SCOPE_CONSISTENT = (
    "("
    "  scope = 'enclosure' AND enclosure_id IS NOT NULL AND rack_id IS NULL"
    '  AND shelf IS NULL AND "column" IS NULL AND compartment_id IS NULL'
    "  AND cabinet_id IS NULL AND room_id IS NULL"
    ") OR ("
    "  scope = 'shelf' AND rack_id IS NOT NULL AND shelf IS NOT NULL"
    '  AND "column" IS NULL AND enclosure_id IS NULL AND compartment_id IS NULL'
    "  AND cabinet_id IS NULL AND room_id IS NULL"
    ") OR ("
    "  scope = 'column' AND rack_id IS NOT NULL AND shelf IS NULL"
    '  AND "column" IS NOT NULL AND enclosure_id IS NULL AND compartment_id IS NULL'
    "  AND cabinet_id IS NULL AND room_id IS NULL"
    ") OR ("
    "  scope = 'rack' AND rack_id IS NOT NULL AND shelf IS NULL"
    '  AND "column" IS NULL AND enclosure_id IS NULL AND compartment_id IS NULL'
    "  AND cabinet_id IS NULL AND room_id IS NULL"
    ") OR ("
    "  scope = 'compartment' AND compartment_id IS NOT NULL AND rack_id IS NULL"
    '  AND shelf IS NULL AND "column" IS NULL AND enclosure_id IS NULL'
    "  AND cabinet_id IS NULL AND room_id IS NULL"
    ") OR ("
    "  scope = 'cabinet' AND cabinet_id IS NOT NULL AND compartment_id IS NULL"
    '  AND rack_id IS NULL AND shelf IS NULL AND "column" IS NULL'
    "  AND enclosure_id IS NULL AND room_id IS NULL"
    ") OR ("
    "  scope = 'room' AND room_id IS NOT NULL AND cabinet_id IS NULL"
    "  AND compartment_id IS NULL AND rack_id IS NULL AND shelf IS NULL"
    '  AND "column" IS NULL AND enclosure_id IS NULL'
    ")"
)


def _check_referential_integrity() -> None:
    """Fail loudly if the migration left a dangling reference behind."""
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return
    violations = bind.execute(sa.text("PRAGMA foreign_key_check")).fetchall()
    if violations:
        message = f"the housing migration left dangling references: {violations!r}"
        raise RuntimeError(message)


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


def upgrade() -> None:
    """Apply the change."""
    op.create_table(
        "room",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "cabinet",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.Column("width_mm", sa.Integer(), nullable=False),
        sa.Column("height_mm", sa.Integer(), nullable=False),
        sa.Column("depth_front_mm", sa.Integer(), nullable=True),
        sa.Column("depth_back_mm", sa.Integer(), nullable=True),
        sa.Column("panel_mm", sa.Integer(), nullable=False),
        sa.Column("plinth_mm", sa.Integer(), nullable=False),
        sa.Column("location", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint("width_mm BETWEEN 100 AND 10000", name="ck_cabinet_width"),
        sa.CheckConstraint("height_mm BETWEEN 100 AND 5000", name="ck_cabinet_height"),
        sa.CheckConstraint("panel_mm BETWEEN 0 AND 100", name="ck_cabinet_panel"),
        sa.CheckConstraint("plinth_mm BETWEEN 0 AND 500", name="ck_cabinet_plinth"),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], name="fk_cabinet_room_id_room"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_cabinet_room_id", "cabinet", ["room_id"], unique=False)

    op.create_table(
        "rack",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.Column("shelf_count", sa.Integer(), nullable=False),
        sa.Column("shelf_pitch_mm", sa.Integer(), nullable=False),
        sa.Column("shelf_thickness_mm", sa.Integer(), nullable=False),
        sa.Column("divider_mm", sa.Integer(), nullable=False),
        sa.Column("shelf_labelling", AXIS_LABELLING, nullable=False),
        sa.Column("column_labelling", AXIS_LABELLING, nullable=False),
        sa.Column("shelf_labels", sa.JSON(), nullable=True),
        sa.Column("position_template", sa.String(length=64), nullable=False),
        sa.Column("location", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint("shelf_count BETWEEN 1 AND 40", name="ck_rack_shelf_count"),
        sa.CheckConstraint("shelf_pitch_mm BETWEEN 10 AND 1000", name="ck_rack_shelf_pitch"),
        sa.CheckConstraint(
            "shelf_thickness_mm BETWEEN 0 AND 100 AND shelf_thickness_mm < shelf_pitch_mm",
            name="ck_rack_shelf_thickness",
        ),
        sa.CheckConstraint("divider_mm BETWEEN 0 AND 100", name="ck_rack_divider"),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], name="fk_rack_room_id_room"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_rack_room_id", "rack", ["room_id"], unique=False)

    op.create_table(
        "rack_column",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("rack_id", sa.Integer(), nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=32), nullable=True),
        sa.Column("width_mm", sa.Integer(), nullable=False),
        sa.Column("box_model", sa.String(length=64), nullable=True),
        sa.Column("box_width_mm", sa.Integer(), nullable=True),
        sa.Column("box_depth_mm", sa.Integer(), nullable=True),
        sa.Column("box_height_mm", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint('"index" >= 1', name="ck_rack_column_index_positive"),
        sa.CheckConstraint("width_mm > 0", name="ck_rack_column_width"),
        sa.ForeignKeyConstraint(["rack_id"], ["rack.id"], name="fk_rack_column_rack_id_rack"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rack_id", "index", name="uq_rack_column_index"),
    )
    op.create_index("ix_rack_column_rack_id", "rack_column", ["rack_id"], unique=False)

    op.create_table(
        "compartment",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cabinet_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("column", sa.Integer(), nullable=False),
        sa.Column("kind", COMPARTMENT_KIND, nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("x_mm", sa.Integer(), nullable=False),
        sa.Column("y_mm", sa.Integer(), nullable=False),
        sa.Column("width_mm", sa.Integer(), nullable=False),
        sa.Column("height_mm", sa.Integer(), nullable=False),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column("rack_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "enclosure_id IS NULL OR rack_id IS NULL", name="ck_compartment_single_target"
        ),
        sa.CheckConstraint("width_mm > 0 AND height_mm > 0", name="ck_compartment_size"),
        sa.CheckConstraint("x_mm >= 0 AND y_mm >= 0", name="ck_compartment_origin"),
        sa.ForeignKeyConstraint(
            ["cabinet_id"], ["cabinet.id"], name="fk_compartment_cabinet_id_cabinet"
        ),
        sa.ForeignKeyConstraint(
            ["enclosure_id"], ["enclosure.id"], name="fk_compartment_enclosure_id_enclosure"
        ),
        sa.ForeignKeyConstraint(["rack_id"], ["rack.id"], name="fk_compartment_rack_id_rack"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cabinet_id", "level", "column", name="uq_compartment_place"),
        sa.UniqueConstraint("enclosure_id", name="uq_compartment_enclosure"),
        sa.UniqueConstraint("rack_id", name="uq_compartment_rack"),
    )
    op.create_index("ix_compartment_cabinet_id", "compartment", ["cabinet_id"], unique=False)

    op.create_table(
        "entity_binding",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("scope", ENTITY_SCOPE, nullable=False),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.Column("cabinet_id", sa.Integer(), nullable=True),
        sa.Column("compartment_id", sa.Integer(), nullable=True),
        sa.Column("rack_id", sa.Integer(), nullable=True),
        sa.Column("shelf", sa.Integer(), nullable=True),
        sa.Column("column", sa.Integer(), nullable=True),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column("role", ENTITY_ROLE, nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(BINDING_SCOPE_CONSISTENT, name="ck_entity_binding_scope"),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], name="fk_entity_binding_room_id_room"),
        sa.ForeignKeyConstraint(
            ["cabinet_id"], ["cabinet.id"], name="fk_entity_binding_cabinet_id_cabinet"
        ),
        sa.ForeignKeyConstraint(
            ["compartment_id"],
            ["compartment.id"],
            name="fk_entity_binding_compartment_id_compartment",
        ),
        sa.ForeignKeyConstraint(["rack_id"], ["rack.id"], name="fk_entity_binding_rack_id_rack"),
        sa.ForeignKeyConstraint(
            ["enclosure_id"], ["enclosure.id"], name="fk_entity_binding_enclosure_id_enclosure"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scope",
            "room_id",
            "cabinet_id",
            "compartment_id",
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
    op.add_column("enclosure", sa.Column("room_id", sa.Integer(), nullable=True))
    op.create_index("ix_enclosure_rack_id", "enclosure", ["rack_id"], unique=False)
    op.create_index(
        "uq_enclosure_rack_position", "enclosure", ["rack_id", "shelf", "column"], unique=True
    )
    _drop_carried_over_columns()

    _check_referential_integrity()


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
            "room_id": None,
            "cabinet_id": None,
            "compartment_id": None,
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
    for column in ("room_id", "column", "shelf", "rack_id"):
        if bind.dialect.name == "sqlite":
            op.execute(sa.text(f'ALTER TABLE enclosure DROP COLUMN "{column}"'))
        else:
            op.drop_column("enclosure", column)

    op.drop_index("ix_entity_binding_rack_place", table_name="entity_binding")
    op.drop_index("ix_entity_binding_enclosure_id", table_name="entity_binding")
    op.drop_table("entity_binding")
    op.drop_index("ix_compartment_cabinet_id", table_name="compartment")
    op.drop_table("compartment")
    op.drop_index("ix_rack_column_rack_id", table_name="rack_column")
    op.drop_table("rack_column")
    op.drop_index("ix_rack_room_id", table_name="rack")
    op.drop_table("rack")
    op.drop_index("ix_cabinet_room_id", table_name="cabinet")
    op.drop_table("cabinet")
    op.drop_table("room")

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
