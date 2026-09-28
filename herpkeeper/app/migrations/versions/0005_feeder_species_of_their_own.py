"""feeder species in a table of their own, and an order for the sizes

Revision ID: 0005
Revises: 0004

The feeder tables were built pointing at `species`, the table of kept animals.
A kept species carries a UID prefix, a juvenile and an adult feeding interval
and an incubation window, and all four are required. A mouse has none of them,
so mastomys could only go in with four invented values — and every screen that
offers a species to pick from would have had to remember to leave the food out
of the list. One forgotten filter and a cockroach is on offer as the species of
a new snake.

So the food gets its own table. It carries what is actually true of a feeder: a
name in both languages, a latin name, and how it is kept — a rodent counted by
the litter, a roach bin, a box of bought crickets.

`feeder_item` also gains the order its sizes are shown in. Pinky, fuzzy, hopper,
weaned, adult is not alphabetical, and only the rodents have ages to sort by, so
the order is written down rather than worked out.

The four feeder tables are dropped and built again rather than altered. Their
foreign keys were created without names, and an unnamed constraint cannot be
dropped in a SQLite batch alter. Nothing is lost by it: no released version —
0.0.1 through 0.0.23 — has a screen, an importer or a seed that writes a
`feeder_item`, a `colony`, a `litter` or a `stock_movement`, so the four tables
are empty in every database this migration can meet.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.columns

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Children first, so no drop is left pointing at a table that is already gone.
IN_DEPENDENCY_ORDER: tuple[str, ...] = ("stock_movement", "litter", "colony", "feeder_item")

FEEDER_KIND = sa.Enum("rodent", "roach", "cricket", name="feederkind", native_enum=False)
COLONY_KIND = sa.Enum(
    "rodent_breeding",
    "rodent_growout",
    "roach",
    "cricket_storage",
    name="colonykind",
    native_enum=False,
)
STOCK_REASON = sa.Enum(
    "birth",
    "purchase",
    "harvest",
    "feed",
    "death",
    "cull",
    "census",
    "transfer",
    name="stockreason",
    native_enum=False,
)


def _drop_the_feeder_tables() -> None:
    for table in IN_DEPENDENCY_ORDER:
        op.drop_table(table)


def _create_feeder_item(species_table: str) -> None:
    columns = [
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("size_code", sa.String(length=32), nullable=False),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("age_from_days", sa.Integer(), nullable=True),
        sa.Column("age_to_days", sa.Integer(), nullable=True),
        sa.Column("unit_weight_g", sa.Double(), nullable=True),
        sa.Column("min_stock", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
    ]
    if species_table == "feeder_species":
        columns.insert(3, sa.Column("sort_order", sa.Integer(), nullable=False))
    op.create_table(
        "feeder_item",
        *columns,
        sa.ForeignKeyConstraint(["species_id"], [f"{species_table}.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("species_id", "size_code", name="uq_feeder_item_species_size"),
    )
    with op.batch_alter_table("feeder_item", schema=None) as batch:
        batch.create_index(batch.f("ix_feeder_item_species_id"), ["species_id"], unique=False)


def _create_colony(species_table: str) -> None:
    op.create_table(
        "colony",
        sa.Column("kind", COLONY_KIND, nullable=False),
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("enclosure_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("founded_at", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["enclosure_id"], ["enclosure.id"]),
        sa.ForeignKeyConstraint(["species_id"], [f"{species_table}.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    with op.batch_alter_table("colony", schema=None) as batch:
        batch.create_index(batch.f("ix_colony_species_id"), ["species_id"], unique=False)


def _create_litter() -> None:
    op.create_table(
        "litter",
        sa.Column("colony_id", sa.Integer(), nullable=False),
        sa.Column("born_date", sa.Date(), nullable=False),
        sa.Column("count_born", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["colony_id"], ["colony.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("litter", schema=None) as batch:
        batch.create_index(batch.f("ix_litter_born_date"), ["born_date"], unique=False)
        batch.create_index(batch.f("ix_litter_colony_id"), ["colony_id"], unique=False)


def _create_stock_movement() -> None:
    op.create_table(
        "stock_movement",
        sa.Column("colony_id", sa.Integer(), nullable=True),
        sa.Column("feeder_item_id", sa.Integer(), nullable=False),
        sa.Column("litter_id", sa.Integer(), nullable=True),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reason", STOCK_REASON, nullable=False),
        sa.Column("ts", app.columns.UtcDateTime(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=True),
        sa.Column("unit_price", app.columns.Money(length=24), nullable=True),
        sa.Column("supplier", sa.String(length=128), nullable=True),
        sa.Column("user", sa.String(length=128), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["colony_id"], ["colony.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"]),
        sa.ForeignKeyConstraint(["feeder_item_id"], ["feeder_item.id"]),
        sa.ForeignKeyConstraint(["litter_id"], ["litter.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("stock_movement", schema=None) as batch:
        batch.create_index(
            batch.f("ix_stock_movement_feeder_item_id"), ["feeder_item_id"], unique=False
        )
        batch.create_index("ix_stock_movement_item_ts", ["feeder_item_id", "ts"], unique=False)
        batch.create_index(batch.f("ix_stock_movement_ts"), ["ts"], unique=False)


def upgrade() -> None:
    """Add the feeder species table and build the feeder tables against it."""
    _drop_the_feeder_tables()

    op.create_table(
        "feeder_species",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("kind", FEEDER_KIND, nullable=False),
        sa.Column("name_i18n", sa.JSON(), nullable=False),
        sa.Column("latin", sa.String(length=128), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", app.columns.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.columns.UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    _create_feeder_item("feeder_species")
    _create_colony("feeder_species")
    _create_litter()
    _create_stock_movement()


def downgrade() -> None:
    """Build the feeder tables against the kept species again."""
    _drop_the_feeder_tables()
    op.drop_table("feeder_species")

    _create_feeder_item("species")
    _create_colony("species")
    _create_litter()
    _create_stock_movement()
