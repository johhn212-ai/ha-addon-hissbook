"""the species profile, and reference data that knows whose it is

Revision ID: 0006
Revises: 0005

Two changes that belong together.

**The species becomes a record rather than a prefix.** Until now a kept species
carried a UID prefix, two feeding intervals and an incubation window, and
nothing else: how big the animal gets, how long it lives, whether it needs
ultraviolet and at what index, whether it sheds, whether it is cooled over
winter, and what the law says about it were all facts the keeper had to hold in
their head. Every one of the new columns is optional, because a figure nobody
can corroborate is better left empty than guessed - the card then says "not
known", which is true.

**Reference data gets an owner.** `species`, `gene`, `named_combo`,
`housing_rule`, `feeder_species` and `feeder_item` all get `source` and
`customised`. The seed files say, in as many words, to adjust the numbers to
your own practice; until now the seed read them on every start and put every
row back the way it shipped, so any such adjustment lasted until the next
restart. Only `feeder_item.min_stock` was spared, with a comment explaining
why - which is the same reason, noticed once.

Every row that exists when this migration runs came from the seed, because
until now there was no other way for one to get there, so they are all marked
`builtin`. Rows written from here on default to `own`.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RECORD_SOURCE = sa.Enum("builtin", "own", name="recordsource", native_enum=False)
SPECIES_GROUP = sa.Enum(
    "snake",
    "lizard",
    "tortoise",
    "turtle",
    "amphibian",
    "invertebrate",
    "other",
    name="speciesgroup",
    native_enum=False,
)
ACTIVITY = sa.Enum("diurnal", "crepuscular", "nocturnal", name="activity", native_enum=False)
UVB_NEED = sa.Enum("none", "beneficial", "required", name="uvbneed", native_enum=False)
BRUMATION = sa.Enum("none", "optional", "recommended", name="brumation", native_enum=False)
EXPERIENCE = sa.Enum("beginner", "intermediate", "advanced", name="experience", native_enum=False)
CITES = sa.Enum("none", "i", "ii", "iii", name="citesappendix", native_enum=False)
EU_ANNEX = sa.Enum("none", "a", "b", "c", "d", name="euannex", native_enum=False)

# Every table the seed writes to. A screen for editing each one arrives with the
# feature that needs it; the columns arrive now, so no later migration has to
# touch a table that five others point at.
OWNED: tuple[str, ...] = (
    "species",
    "gene",
    "named_combo",
    "housing_rule",
    "feeder_species",
    "feeder_item",
)

PROFILE_COLUMNS: tuple[sa.Column, ...] = (
    sa.Column("group", SPECIES_GROUP, nullable=False, server_default="other"),
    sa.Column("adult_length_mm_min", sa.Integer(), nullable=True),
    sa.Column("adult_length_mm_max", sa.Integer(), nullable=True),
    sa.Column("adult_weight_g_min", sa.Integer(), nullable=True),
    sa.Column("adult_weight_g_max", sa.Integer(), nullable=True),
    sa.Column("lifespan_years_typical", sa.Integer(), nullable=True),
    sa.Column("lifespan_years_max", sa.Integer(), nullable=True),
    sa.Column("activity", ACTIVITY, nullable=True),
    sa.Column("uvb", UVB_NEED, nullable=True),
    sa.Column("uvi_min_tenths", sa.Integer(), nullable=True),
    sa.Column("uvi_max_tenths", sa.Integer(), nullable=True),
    sa.Column("sheds", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    sa.Column("brumation", BRUMATION, nullable=True),
    sa.Column("experience", EXPERIENCE, nullable=True),
    sa.Column("cites", CITES, nullable=False, server_default="none"),
    sa.Column("eu_annex", EU_ANNEX, nullable=False, server_default="none"),
    sa.Column("legal_i18n", sa.JSON(), nullable=True),
    sa.Column("care_i18n", sa.JSON(), nullable=True),
    sa.Column("sources", sa.JSON(), nullable=True),
    sa.Column("notes", sa.Text(), nullable=True),
)

PROFILE_NAMES: tuple[str, ...] = tuple(column.name for column in PROFILE_COLUMNS)


def upgrade() -> None:
    """Give the species its profile and every shipped row an owner."""
    for table in OWNED:
        op.add_column(
            table, sa.Column("source", RECORD_SOURCE, nullable=False, server_default="own")
        )
        op.add_column(
            table,
            sa.Column("customised", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        )
        op.execute(sa.text(f"UPDATE {table} SET source = 'builtin'"))  # noqa: S608

    for column in PROFILE_COLUMNS:
        op.add_column("species", column)


def downgrade() -> None:
    """Take the profile and the ownership back off."""
    with op.batch_alter_table("species", schema=None) as batch:
        for name in PROFILE_NAMES:
            batch.drop_column(name)

    for table in OWNED:
        with op.batch_alter_table(table, schema=None) as batch:
            batch.drop_column("customised")
            batch.drop_column("source")
