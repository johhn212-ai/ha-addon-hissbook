"""housing, husbandry rules, circuits and maintenance

Revision ID: 0002
Revises: 0001

An enclosure used to be a flat row whose name carried the rack and the slot, and
it held five fixed Home Assistant entity columns. Neither survives a second
keeper. A name cannot be drawn, moved or counted, five columns do not cover a
probe that measures a whole shelf, and two of three cabinets in a real flat are
not racks at all: they mix a terrarium, an incubator, a column of tubs and a
compartment full of wiring.

What a keeper can describe after this, all of it in millimetres, the same
figures a joiner works to:

* room, cabinet, compartment — a cabinet is the outer box and a compartment is
  one opening in it, holding an enclosure, a rack, or nothing that keeps
  animals;
* rack and rack_column — a grid with a shelf pitch, whose columns carry their
  own width and their own box model, because one rack often mixes two tubs;
* box_model — the tubs on the market, so a size is looked up, not typed;
* housing_template — a rack or a cabinet somebody has already worked out, kept
  as a document because it is read once, to build the real records;
* entity_binding at seven levels, from one box out to the room;
* circuit — what feeds a place, with its breaker, bimetal and thermal cut-out;
* climate_target — what a place is supposed to read, per species or per
  enclosure, so out of range is a fact rather than an opinion;
* housing_rule — how much floor a species needs, as the hobby states it;
* placement — where an animal was and since when, because the pointer on the
  animal only answers where it is now;
* maintenance_item and maintenance_log — the parts that wear out, a UVB tube
  above all, which still lights long after it stops emitting.

The five old columns are carried over as enclosure scoped bindings before they
are dropped, so nothing is lost. They are dropped in place rather than by
rebuilding the table: five other tables point at enclosure and a rebuild is
where their references get lost. For the same reason the new columns on
enclosure carry a unique index rather than a foreign key, and the rules that
would have been check constraints are validated in app.racks and app.housing.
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
    sa.column("circuit_id", sa.Integer),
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


def _check_referential_integrity() -> None:
    """Fail loudly if the migration left a dangling reference behind."""
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return
    violations = bind.execute(sa.text("PRAGMA foreign_key_check")).fetchall()
    if violations:
        message = f"the housing migration left dangling references: {violations!r}"
        raise RuntimeError(message)


def _drop_columns(table: str, columns: Sequence[str]) -> None:
    """Drop columns without rebuilding the table.

    Rebuilding enclosure would put every reference the other tables hold to it
    at risk, so the columns go with ALTER TABLE ... DROP COLUMN, which SQLite
    has been able to do since 3.35.
    """
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        version = str(bind.execute(sa.text("SELECT sqlite_version()")).scalar_one())
        parts = tuple(int(part) for part in version.split(".")[:2])
        if parts < (3, 35):
            message = (
                f"SQLite {version} cannot drop a column in place, and rebuilding the "
                f"{table} table would risk the references other tables hold to it. "
                "Upgrade to SQLite 3.35 or newer and run the migration again."
            )
            raise RuntimeError(message)
        for column in columns:
            op.execute(sa.text(f'ALTER TABLE {table} DROP COLUMN "{column}"'))
        return
    for column in columns:
        op.drop_column(table, column)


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
            "circuit_id": None,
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


def _carry_bindings_back_into_columns() -> None:
    """Write enclosure scoped bindings back into the five columns they came from."""
    bind = op.get_bind()
    for column, role in CARRIED_OVER:
        bind.execute(
            sa.text(
                f"UPDATE enclosure SET {column} = ("  # noqa: S608 - names are literals above
                "  SELECT entity_id FROM entity_binding"
                "  WHERE entity_binding.enclosure_id = enclosure.id"
                "    AND entity_binding.scope = 'enclosure'"
                "    AND entity_binding.role = :role"
                "  LIMIT 1"
                ")"
            ),
            {"role": role},
        )


def upgrade() -> None:
    """Apply the change."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table(
        "box_model",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("vendor", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("width_mm", sa.Integer(), nullable=False),
        sa.Column("depth_mm", sa.Integer(), nullable=False),
        sa.Column("height_mm", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "housing_template",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("rack", "cabinet", name="templatekind", native_enum=False),
            nullable=False,
        ),
        sa.Column(
            "source",
            sa.Enum("builtin", "own", name="templatesource", native_enum=False),
            nullable=False,
        ),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("vendor", sa.String(length=64), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("payload_version", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint("payload_version >= 1", name="ck_housing_template_payload_version"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "room",
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "cabinet",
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
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint("height_mm BETWEEN 100 AND 5000", name="ck_cabinet_height"),
        sa.CheckConstraint("panel_mm BETWEEN 0 AND 100", name="ck_cabinet_panel"),
        sa.CheckConstraint("plinth_mm BETWEEN 0 AND 500", name="ck_cabinet_plinth"),
        sa.CheckConstraint("width_mm BETWEEN 100 AND 10000", name="ck_cabinet_width"),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["room.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    with op.batch_alter_table("cabinet", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_cabinet_room_id"), ["room_id"], unique=False)

    op.create_table(
        "climate_target",
        sa.Column("species_id", sa.Integer(), nullable=True),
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
        sa.Column(
            "season",
            sa.Enum(
                "year_round", "cooling", "breeding", "incubation", name="season", native_enum=False
            ),
            nullable=False,
        ),
        sa.Column("day_min_tenths", sa.Integer(), nullable=True),
        sa.Column("day_max_tenths", sa.Integer(), nullable=True),
        sa.Column("night_min_tenths", sa.Integer(), nullable=True),
        sa.Column("night_max_tenths", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "(species_id IS NOT NULL) + (enclosure_id IS NOT NULL) = 1",
            name="ck_climate_target_single_place",
        ),
        sa.CheckConstraint(
            "day_min_tenths IS NULL OR day_max_tenths IS NULL OR day_min_tenths <= day_max_tenths",
            name="ck_climate_target_day_order",
        ),
        sa.CheckConstraint(
            "night_min_tenths IS NULL OR night_max_tenths IS NULL OR night_min_tenths <= night_max_tenths",
            name="ck_climate_target_night_order",
        ),
        sa.ForeignKeyConstraint(
            ["enclosure_id"],
            ["enclosure.id"],
        ),
        sa.ForeignKeyConstraint(
            ["species_id"],
            ["species.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "species_id", "enclosure_id", "role", "season", name="uq_climate_target_place_role"
        ),
    )
    op.create_table(
        "housing_rule",
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("length_factor_tenths", sa.Integer(), nullable=False),
        sa.Column("width_factor_tenths", sa.Integer(), nullable=False),
        sa.Column("min_floor_area_cm2", sa.Integer(), nullable=True),
        sa.Column("strict", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "length_factor_tenths > 0 AND width_factor_tenths > 0", name="ck_housing_rule_factors"
        ),
        sa.ForeignKeyConstraint(
            ["species_id"],
            ["species.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("species_id", "code", name="uq_housing_rule_species_code"),
    )
    with op.batch_alter_table("housing_rule", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_housing_rule_species_id"), ["species_id"], unique=False
        )

    op.create_table(
        "rack",
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.Column("shelf_count", sa.Integer(), nullable=False),
        sa.Column("shelf_pitch_mm", sa.Integer(), nullable=False),
        sa.Column("shelf_thickness_mm", sa.Integer(), nullable=False),
        sa.Column("divider_mm", sa.Integer(), nullable=False),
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
        sa.Column("position_template", sa.String(length=64), nullable=False),
        sa.Column("location", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint("divider_mm BETWEEN 0 AND 100", name="ck_rack_divider"),
        sa.CheckConstraint("shelf_count BETWEEN 1 AND 40", name="ck_rack_shelf_count"),
        sa.CheckConstraint("shelf_pitch_mm BETWEEN 10 AND 1000", name="ck_rack_shelf_pitch"),
        sa.CheckConstraint(
            "shelf_thickness_mm BETWEEN 0 AND 100 AND shelf_thickness_mm < shelf_pitch_mm",
            name="ck_rack_shelf_thickness",
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["room.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    with op.batch_alter_table("rack", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_rack_room_id"), ["room_id"], unique=False)

    op.create_table(
        "compartment",
        sa.Column("cabinet_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("column", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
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
            ),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("x_mm", sa.Integer(), nullable=False),
        sa.Column("y_mm", sa.Integer(), nullable=False),
        sa.Column("width_mm", sa.Integer(), nullable=False),
        sa.Column("height_mm", sa.Integer(), nullable=False),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column("rack_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "enclosure_id IS NULL OR rack_id IS NULL", name="ck_compartment_single_target"
        ),
        sa.CheckConstraint("width_mm > 0 AND height_mm > 0", name="ck_compartment_size"),
        sa.CheckConstraint("x_mm >= 0 AND y_mm >= 0", name="ck_compartment_origin"),
        sa.ForeignKeyConstraint(
            ["cabinet_id"],
            ["cabinet.id"],
        ),
        sa.ForeignKeyConstraint(
            ["enclosure_id"],
            ["enclosure.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rack_id"],
            ["rack.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cabinet_id", "level", "column", name="uq_compartment_place"),
        sa.UniqueConstraint("enclosure_id", name="uq_compartment_enclosure"),
        sa.UniqueConstraint("rack_id", name="uq_compartment_rack"),
    )
    with op.batch_alter_table("compartment", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_compartment_cabinet_id"), ["cabinet_id"], unique=False)

    op.create_table(
        "placement",
        sa.Column("animal_id", sa.Integer(), nullable=False),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column("moved_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column(
            "reason",
            sa.Enum(
                "arrival",
                "move",
                "quarantine",
                "pairing",
                "growout",
                "sale",
                "death",
                "other",
                name="placementreason",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animal.id"],
        ),
        sa.ForeignKeyConstraint(
            ["enclosure_id"],
            ["enclosure.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("placement", schema=None) as batch_op:
        batch_op.create_index("ix_placement_animal_moved", ["animal_id", "moved_at"], unique=False)
        batch_op.create_index(
            "ix_placement_enclosure_moved", ["enclosure_id", "moved_at"], unique=False
        )

    op.create_table(
        "rack_column",
        sa.Column("rack_id", sa.Integer(), nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=32), nullable=True),
        sa.Column("width_mm", sa.Integer(), nullable=False),
        sa.Column("box_model_id", sa.Integer(), nullable=True),
        sa.Column("box_model", sa.String(length=64), nullable=True),
        sa.Column("box_width_mm", sa.Integer(), nullable=True),
        sa.Column("box_depth_mm", sa.Integer(), nullable=True),
        sa.Column("box_height_mm", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint('"index" >= 1', name="ck_rack_column_index_positive"),
        sa.CheckConstraint("width_mm > 0", name="ck_rack_column_width"),
        sa.ForeignKeyConstraint(
            ["box_model_id"],
            ["box_model.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rack_id"],
            ["rack.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rack_id", "index", name="uq_rack_column_index"),
    )
    with op.batch_alter_table("rack_column", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_rack_column_rack_id"), ["rack_id"], unique=False)

    op.create_table(
        "circuit",
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "heating",
                "lighting",
                "uvb",
                "power",
                "other",
                name="circuitkind",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.Column("cabinet_id", sa.Integer(), nullable=True),
        sa.Column("compartment_id", sa.Integer(), nullable=True),
        sa.Column("rack_id", sa.Integer(), nullable=True),
        sa.Column("rated_w", sa.Integer(), nullable=True),
        sa.Column("breaker", sa.String(length=32), nullable=True),
        sa.Column("bimetal_tenths_c", sa.Integer(), nullable=True),
        sa.Column("thermal_fuse_tenths_c", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "(room_id IS NOT NULL) + (cabinet_id IS NOT NULL) + (compartment_id IS NOT NULL) + (rack_id IS NOT NULL) <= 1",
            name="ck_circuit_single_target",
        ),
        sa.ForeignKeyConstraint(
            ["cabinet_id"],
            ["cabinet.id"],
        ),
        sa.ForeignKeyConstraint(
            ["compartment_id"],
            ["compartment.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rack_id"],
            ["rack.id"],
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["room.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "maintenance_item",
        sa.Column(
            "kind",
            sa.Enum(
                "uvb_tube",
                "heat_mat",
                "heat_cable",
                "thermostat",
                "lamp",
                "substrate",
                "filter",
                "other",
                name="maintenancekind",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=64), nullable=True),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column("compartment_id", sa.Integer(), nullable=True),
        sa.Column("cabinet_id", sa.Integer(), nullable=True),
        sa.Column("rack_id", sa.Integer(), nullable=True),
        sa.Column("installed_on", sa.Date(), nullable=True),
        sa.Column("interval_days", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "(enclosure_id IS NOT NULL) + (compartment_id IS NOT NULL) + (cabinet_id IS NOT NULL) + (rack_id IS NOT NULL) = 1",
            name="ck_maintenance_item_single_place",
        ),
        sa.CheckConstraint(
            "interval_days IS NULL OR interval_days > 0", name="ck_maintenance_item_interval"
        ),
        sa.ForeignKeyConstraint(
            ["cabinet_id"],
            ["cabinet.id"],
        ),
        sa.ForeignKeyConstraint(
            ["compartment_id"],
            ["compartment.id"],
        ),
        sa.ForeignKeyConstraint(
            ["enclosure_id"],
            ["enclosure.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rack_id"],
            ["rack.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "entity_binding",
        sa.Column(
            "scope",
            sa.Enum(
                "enclosure",
                "shelf",
                "column",
                "rack",
                "compartment",
                "cabinet",
                "circuit",
                "room",
                name="entityscope",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.Column("cabinet_id", sa.Integer(), nullable=True),
        sa.Column("compartment_id", sa.Integer(), nullable=True),
        sa.Column("circuit_id", sa.Integer(), nullable=True),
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
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "\n(\n  (room_id IS NOT NULL) + (cabinet_id IS NOT NULL) + (compartment_id IS NOT NULL)\n  + (circuit_id IS NOT NULL) + (rack_id IS NOT NULL) + (enclosure_id IS NOT NULL)\n) = 1\nAND (shelf IS NULL OR rack_id IS NOT NULL)\nAND (\"column\" IS NULL OR rack_id IS NOT NULL)\nAND (shelf IS NULL OR \"column\" IS NULL)\nAND scope = CASE\n  WHEN enclosure_id IS NOT NULL THEN 'enclosure'\n  WHEN rack_id IS NOT NULL AND shelf IS NOT NULL THEN 'shelf'\n  WHEN rack_id IS NOT NULL AND \"column\" IS NOT NULL THEN 'column'\n  WHEN rack_id IS NOT NULL THEN 'rack'\n  WHEN compartment_id IS NOT NULL THEN 'compartment'\n  WHEN cabinet_id IS NOT NULL THEN 'cabinet'\n  WHEN circuit_id IS NOT NULL THEN 'circuit'\n  ELSE 'room'\nEND\n",
            name="ck_entity_binding_scope",
        ),
        sa.ForeignKeyConstraint(
            ["cabinet_id"],
            ["cabinet.id"],
        ),
        sa.ForeignKeyConstraint(
            ["circuit_id"],
            ["circuit.id"],
        ),
        sa.ForeignKeyConstraint(
            ["compartment_id"],
            ["compartment.id"],
        ),
        sa.ForeignKeyConstraint(
            ["enclosure_id"],
            ["enclosure.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rack_id"],
            ["rack.id"],
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["room.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scope",
            "room_id",
            "cabinet_id",
            "compartment_id",
            "circuit_id",
            "rack_id",
            "shelf",
            "column",
            "enclosure_id",
            "role",
            name="uq_entity_binding_target_role",
        ),
    )
    with op.batch_alter_table("entity_binding", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_entity_binding_enclosure_id"), ["enclosure_id"], unique=False
        )
        batch_op.create_index(
            "ix_entity_binding_rack_place", ["rack_id", "shelf", "column"], unique=False
        )

    op.create_table(
        "maintenance_log",
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("done_on", sa.Date(), nullable=False),
        sa.Column(
            "action",
            sa.Enum(
                "installed",
                "replaced",
                "cleaned",
                "checked",
                "removed",
                name="maintenanceaction",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["maintenance_item.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("maintenance_log", schema=None) as batch_op:
        batch_op.create_index("ix_maintenance_log_item_done", ["item_id", "done_on"], unique=False)

    _carry_entities_into_bindings()

    # Plain column additions and indexes only: no foreign key and no check
    # constraint on this table. Either would make SQLite rebuild it, and five
    # other tables point at enclosure, so a rebuild is where their references
    # get lost. The unique index still keeps two boxes out of one slot.
    for column in ("rack_id", "shelf", "column", "room_id", "floor_width_mm", "floor_depth_mm"):
        op.add_column("enclosure", sa.Column(column, sa.Integer(), nullable=True))
    op.create_index("ix_enclosure_rack_id", "enclosure", ["rack_id"], unique=False)
    op.create_index(
        "uq_enclosure_rack_position", "enclosure", ["rack_id", "shelf", "column"], unique=True
    )
    _drop_columns("enclosure", [name for name, _role in CARRIED_OVER])

    _check_referential_integrity()


def downgrade() -> None:
    """Undo the change."""
    # ### commands auto generated by Alembic - please adjust! ###
    for column, _role in CARRIED_OVER:
        op.add_column("enclosure", sa.Column(column, sa.String(length=128), nullable=True))
    _carry_bindings_back_into_columns()
    op.drop_index("uq_enclosure_rack_position", table_name="enclosure")
    op.drop_index("ix_enclosure_rack_id", table_name="enclosure")
    _drop_columns(
        "enclosure", ["floor_depth_mm", "floor_width_mm", "room_id", "column", "shelf", "rack_id"]
    )

    with op.batch_alter_table("maintenance_log", schema=None) as batch_op:
        batch_op.drop_index("ix_maintenance_log_item_done")

    op.drop_table("maintenance_log")
    with op.batch_alter_table("entity_binding", schema=None) as batch_op:
        batch_op.drop_index("ix_entity_binding_rack_place")
        batch_op.drop_index(batch_op.f("ix_entity_binding_enclosure_id"))

    op.drop_table("entity_binding")
    op.drop_table("maintenance_item")
    op.drop_table("circuit")
    with op.batch_alter_table("rack_column", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_rack_column_rack_id"))

    op.drop_table("rack_column")
    with op.batch_alter_table("placement", schema=None) as batch_op:
        batch_op.drop_index("ix_placement_enclosure_moved")
        batch_op.drop_index("ix_placement_animal_moved")

    op.drop_table("placement")
    with op.batch_alter_table("compartment", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_compartment_cabinet_id"))

    op.drop_table("compartment")
    with op.batch_alter_table("rack", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_rack_room_id"))

    op.drop_table("rack")
    with op.batch_alter_table("housing_rule", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_housing_rule_species_id"))

    op.drop_table("housing_rule")
    op.drop_table("climate_target")
    with op.batch_alter_table("cabinet", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_cabinet_room_id"))

    op.drop_table("cabinet")
    op.drop_table("room")
    op.drop_table("housing_template")
    op.drop_table("box_model")

    _check_referential_integrity()
