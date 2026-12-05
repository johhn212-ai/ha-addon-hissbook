"""Identities that hold beyond one database: the catalogue's keys and every row's sync id.

Nothing is synchronised yet. What is tested is the groundwork: that every
table is placed in a category, that every row that will one day travel has an
identity it keeps - through the seed, a backup, an export and a migration - and
that the seed finds the catalogue's rows by their keys and by nothing else.
"""

from __future__ import annotations

import io
import json
import logging
import random
import re
import shutil
import sqlite3
import uuid
import zipfile
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from alembic import command
from sqlalchemy import Column, Engine, Integer, MetaData, Table, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app import catalogue_bundle, catalogue_keys, data_export
from app.backup import perform_backup
from app.breeding import create_clutch, create_pairing, hatch
from app.catalogue_keys import is_key, join, sync_id_for
from app.catalogue_source import CATALOGUE_DIR, CatalogueError, validate
from app.db import create_database_engine, get_engine, session_scope
from app.enums import AnimalStatus, DietRole, FoodGroup, RecordSource, Sex, Zygosity
from app.importing import apply_housing
from app.migrate import build_config, upgrade_to_head
from app.models import (
    Animal,
    AnimalGene,
    Base,
    Gene,
    GeneLine,
    Room,
    SeedDismissal,
    Species,
    SpeciesDiet,
)
from app.seeding import SEED_DIR, SeedError, dismiss, load_seed
from app.settings import Settings, get_settings
from app.sync_registry import REGISTRY, SyncCategory, tables_in, unplaced
from tests.test_importing import _document

UUID4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
NOW = "2026-01-01 00:00:00"


def _columns(connection: Any, table: str) -> dict[str, bool]:  # noqa: ANN401
    """Return a table's columns, each with whether it is NOT NULL."""
    return {
        row[1]: bool(row[3]) for row in connection.exec_driver_sql(f'PRAGMA table_info("{table}")')
    }


def _unique_indexes(connection: Any, table: str) -> set[tuple[str, ...]]:  # noqa: ANN401
    found: set[tuple[str, ...]] = set()
    for row in connection.exec_driver_sql(f'PRAGMA index_list("{table}")'):
        if row[2]:
            columns = connection.exec_driver_sql(f'PRAGMA index_info("{row[1]}")').all()
            found.add(tuple(column[2] for column in columns))
    return found


def _identities(connection: Any) -> dict[str, dict[int, tuple[str | None, str]]]:  # noqa: ANN401
    """Return every catalogue row's key and sync id, by table and id."""
    return {
        table: {
            row_id: (key, sync_id)
            for row_id, key, sync_id in connection.exec_driver_sql(
                f'SELECT id, catalog_key, sync_id FROM "{table}"'  # noqa: S608
            )
        }
        for table in tables_in(SyncCategory.CATALOG)
    }


# The registry


def test_every_table_of_the_model_is_placed_in_a_category() -> None:
    assert unplaced(Base.metadata.tables) == []
    assert set(REGISTRY) == set(Base.metadata.tables)


def test_a_new_table_nobody_placed_is_caught() -> None:
    metadata = MetaData()
    for table in Base.metadata.tables.values():
        table.to_metadata(metadata)
    Table("gene_rumour", metadata, Column("id", Integer, primary_key=True))

    assert unplaced(metadata.tables) == ["gene_rumour"]


def test_the_columns_follow_the_category_in_the_migrated_database(
    seeded_database: Path,
) -> None:
    with get_engine().connect() as connection:
        for table, category in REGISTRY.items():
            columns = _columns(connection, table)
            unique = _unique_indexes(connection, table)
            if category is SyncCategory.LOCAL_ONLY:
                assert "sync_id" not in columns, table
                assert "catalog_key" not in columns, table
                continue
            assert columns.get("sync_id") is True, f"{table}.sync_id is not NOT NULL"
            assert ("sync_id",) in unique, table
            if category is SyncCategory.CATALOG:
                assert columns.get("catalog_key") is False, table
                assert ("catalog_key",) in unique, table
            else:
                assert "catalog_key" not in columns, table


# The catalogue's rows


def test_every_shipped_row_has_its_key_and_the_sync_id_the_key_gives(
    seeded_database: Path,
) -> None:
    catalogue = validate()
    with get_engine().connect() as connection:
        identities = _identities(connection)
    for table, rows in identities.items():
        keys = {key for key, _ in rows.values() if key is not None}
        assert keys == catalogue.keys(table), table
        for key, sync_id in rows.values():
            assert key is not None, table
            assert is_key(key)
            assert sync_id == sync_id_for(table, key)


def test_the_same_catalogue_gives_the_same_identities_in_any_order(
    seeded_database: Path, isolated_database: Path, tmp_path: Path
) -> None:
    """Two installs read the files in another order; ids differ, identities do not."""
    with get_engine().connect() as connection:
        shipped = {table: set(rows.values()) for table, rows in _identities(connection).items()}
    shuffled = _shuffled_catalogue(tmp_path)
    path = tmp_path / "other.db"
    engine = create_database_engine(path)
    try:
        upgrade_to_head(engine)
        with sessionmaker(bind=engine)() as session:
            load_seed(session, shuffled)
            session.commit()
        with engine.connect() as connection:
            other = {table: set(rows.values()) for table, rows in _identities(connection).items()}
    finally:
        engine.dispose()

    assert other == shipped


def _shuffle(data: Any, rng: random.Random) -> Any:  # noqa: ANN401
    """Reorder the records of a parsed file and the owners they are grouped under.

    Only the records move. A list inside a record - its sources, a mix's parts
    in the order the recipe gives them, the two genes of a combination - is a
    value, and stays as it is.
    """
    if isinstance(data, list):
        records = list(data)
        rng.shuffle(records)
        return records
    if not isinstance(data, dict):
        return data
    owners = list(data.items())
    rng.shuffle(owners)
    shuffled: dict[str, Any] = {}
    for owner, content in owners:
        if isinstance(content, list):
            content = _shuffle(content, rng)
        elif isinstance(content, dict) and {"lines", "compatible"} & set(content):
            content = {part: _shuffle(rows, rng) for part, rows in content.items()}
        shuffled[owner] = content
    return shuffled


def _shuffled_catalogue(tmp_path: Path) -> Path:
    directory = tmp_path / "shuffled"
    shutil.copytree(SEED_DIR, directory)
    rng = random.Random(47)  # noqa: S311 - a fixed order to read the files in
    for path in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        path.write_text(
            yaml.safe_dump(_shuffle(data, rng), allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
    return directory


def test_reading_the_files_in_another_order_changes_nothing(
    seeded_session: Session, tmp_path: Path
) -> None:
    before = _identities(seeded_session.connection())

    report = load_seed(seeded_session, _shuffled_catalogue(tmp_path))

    assert not report.changed
    assert _identities(seeded_session.connection()) == before


def test_a_record_added_in_the_middle_moves_nothing(
    seeded_session: Session, tmp_path: Path
) -> None:
    before = _identities(seeded_session.connection())
    directory = tmp_path / "catalogue"
    shutil.copytree(SEED_DIR, directory)
    path = directory / "species.yaml"
    species = yaml.safe_load(path.read_text(encoding="utf-8"))
    newcomer = dict(species[0], code="python_anchietae", latin="Python anchietae")
    newcomer["uid_prefix"] = "PA"
    species.insert(len(species) // 2, newcomer)
    path.write_text(yaml.safe_dump(species, allow_unicode=True), encoding="utf-8")

    report = load_seed(seeded_session, directory)

    after = _identities(seeded_session.connection())
    assert report.species_added == 1
    for table, rows in before.items():
        assert {row_id: after[table][row_id] for row_id in rows} == rows, table
    added = set(after["species"]) - set(before["species"])
    assert [after["species"][row_id][0] for row_id in added] == ["python_anchietae"]


def _rename(directory: Path, name: str, find: str, replace: str) -> None:
    path = directory / name
    path.write_text(path.read_text(encoding="utf-8").replace(find, replace, 1), encoding="utf-8")


def test_a_gene_and_a_line_renamed_in_the_files_keep_their_rows_and_links(
    seeded_session: Session, tmp_path: Path
) -> None:
    gene = seeded_session.scalar(
        select(Gene).where(Gene.catalog_key == "python_regius.desert_ghost")
    )
    line = seeded_session.scalar(
        select(GeneLine).where(GeneLine.catalog_key == "python_regius.desert_ghost.bell")
    )
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert gene is not None and line is not None and species is not None
    animal = Animal(uid="PR-0047", species_id=species.id, sex=Sex.FEMALE)
    seeded_session.add(animal)
    seeded_session.flush()
    seeded_session.add(
        AnimalGene(animal_id=animal.id, gene_id=gene.id, zygosity=Zygosity.VISUAL, line_id=line.id)
    )
    seeded_session.flush()
    gene_id, line_id = gene.id, line.id
    directory = tmp_path / "catalogue"
    shutil.copytree(SEED_DIR, directory)
    _rename(directory, "genes.yaml", "name: Desert Ghost", "name: Desert Ghost (DG)")
    _rename(directory, "gene_lines.yaml", "name: Bell", "name: Bell line")

    report = load_seed(seeded_session, directory)

    assert report.genes_added == report.gene_lines_added == 0
    assert report.genes_updated == report.gene_lines_updated == 1
    renamed = seeded_session.get(Gene, gene_id)
    assert renamed is not None and renamed.name == "Desert Ghost (DG)"
    renamed_line = seeded_session.get(GeneLine, line_id)
    assert renamed_line is not None and renamed_line.name == "Bell line"
    carried = seeded_session.scalar(select(AnimalGene).where(AnimalGene.animal_id == animal.id))
    assert carried is not None
    assert (carried.gene_id, carried.line_id) == (gene_id, line_id)


def test_a_customised_and_a_dismissed_row_stay_the_keepers_by_key(
    seeded_session: Session, tmp_path: Path
) -> None:
    rodent = seeded_session.scalar(
        select(SpeciesDiet).where(SpeciesDiet.catalog_key == "python_regius.rodent")
    )
    egg = seeded_session.scalar(
        select(SpeciesDiet).where(SpeciesDiet.catalog_key == "pantherophis_guttatus.egg")
    )
    assert rodent is not None and egg is not None
    rodent.note_i18n = {"en": "Mine."}
    rodent.customised = True
    dismiss(seeded_session, egg)
    seeded_session.delete(egg)
    seeded_session.flush()

    load_seed(seeded_session, _shuffled_catalogue(tmp_path))

    kept = seeded_session.scalar(
        select(SpeciesDiet).where(SpeciesDiet.catalog_key == "python_regius.rodent")
    )
    assert kept is not None and kept.note_i18n == {"en": "Mine."}
    assert (
        seeded_session.scalar(
            select(SpeciesDiet).where(SpeciesDiet.catalog_key == "pantherophis_guttatus.egg")
        )
        is None
    )
    assert seeded_session.scalar(
        select(SeedDismissal).where(
            SeedDismissal.kind == "species_diet", SeedDismissal.key == "pantherophis_guttatus.egg"
        )
    )


def test_a_row_the_keeper_wrote_leaves_no_dismissal(seeded_session: Session) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    seeded_session.execute(
        SpeciesDiet.__table__.delete().where(
            SpeciesDiet.species_id == species.id, SpeciesDiet.food_group == FoodGroup.FRUIT
        )
    )
    own = SpeciesDiet(
        species_id=species.id,
        food_group=FoodGroup.FRUIT,
        role=DietRole.TREAT,
        source=RecordSource.OWN,
    )
    seeded_session.add(own)
    seeded_session.flush()

    dismiss(seeded_session, own)

    assert own.catalog_key is None
    assert UUID4.match(own.sync_id)
    assert seeded_session.scalar(select(SeedDismissal)) is None


def test_a_keepers_species_under_a_code_the_catalogue_ships_keeps_its_place(
    isolated_database: Path, caplog: pytest.LogCaptureFixture
) -> None:
    upgrade_to_head()
    with session_scope() as session:
        own = Species(
            code="python_regius",
            name_i18n={"en": "Mine"},
            latin="Python regius",
            uid_prefix="MY",
            feed_interval_juvenile_days=7,
            feed_interval_adult_days=14,
            source=RecordSource.OWN,
        )
        session.add(own)
        session.flush()
        own_sync_id = own.sync_id

        with caplog.at_level(logging.WARNING, logger="app.seeding"):
            report = load_seed(session)

        assert report.species_added == 44
        kept = session.scalar(select(Species).where(Species.code == "python_regius"))
        assert kept is not None
        assert (kept.catalog_key, kept.sync_id, kept.name_i18n) == (
            None,
            own_sync_id,
            {"en": "Mine"},
        )
        assert session.scalar(select(Gene).where(Gene.species_id == kept.id)) is None
    assert "python_regius" in caplog.text


# The checks of the files


def _problems(data: dict[str, Any]) -> list[str]:
    return catalogue_keys.read(data).problems


SPECIES = [{"code": "python_regius"}, {"code": "boa_imperator"}]


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"species.yaml": [{"latin": "X"}]}, "species.yaml: [0]: no code"),
        ({"species.yaml": [{"code": "Python-Regius"}]}, "is not a valid key"),
        ({"species.yaml": [{"code": "a" * 49}]}, "longer than 48"),
        (
            {"species.yaml": [{"code": "python_regius"}, {"code": "python_regius"}]},
            "duplicate species key python_regius",
        ),
        (
            {"species.yaml": SPECIES, "genes.yaml": {"python_regius": [{"name": "Clown"}]}},
            "genes.yaml: python_regius[0] Clown: no code",
        ),
        (
            {"species.yaml": SPECIES, "species_diet.yaml": {"no_such": [{"group": "rodent"}]}},
            "species_diet.yaml: no_such: names an unknown species no_such",
        ),
        (
            {
                "species.yaml": SPECIES,
                "genes.yaml": {"python_regius": [{"code": "clown", "name": "Clown"}]},
                "named_combos.yaml": {"python_regius": [{"genes": ["clown", "pied"]}]},
            },
            "named_combos.yaml: python_regius.clown.pied: names an unknown gene python_regius.pied",
        ),
        (
            {
                "species.yaml": [
                    {"code": "python_regius", "deprecated": True, "replaced_by": "nothing"}
                ]
            },
            "replaced_by names an unknown species nothing",
        ),
        (
            {
                "species.yaml": [
                    *SPECIES[1:],
                    {"code": "python_regius", "replaced_by": "boa_imperator"},
                ]
            },
            "replaced_by on a record that is not deprecated",
        ),
        (
            {"species.yaml": [{"code": "python_regius", "deprecated": "yes"}]},
            "deprecated is not true or false",
        ),
        (
            {
                "species.yaml": [
                    {"code": "python_regius", "deprecated": True, "replaced_by": "python_regius"}
                ]
            },
            "replaced_by names the record itself",
        ),
        (
            {
                "species.yaml": SPECIES,
                "species_plant.yaml": {"python_regius": [{"plant": "rosa_spp"}]},
            },
            "species_plant.yaml: python_regius.rosa_spp: names an unknown plant rosa_spp",
        ),
        (
            {
                "species.yaml": [{"code": "x" * 48}],
                "climate_targets.yaml": {"x" * 48: [{"role": "temp_warm", "season": "y" * 48}]},
            },
            "longer than 96",
        ),
    ],
)
def test_a_catalogue_with_wrong_keys_is_named_and_refused(
    data: dict[str, Any], expected: str
) -> None:
    found = _problems(data)

    assert any(expected in problem for problem in found), found


def test_a_withdrawn_record_with_a_successor_is_accepted() -> None:
    data = {
        "species.yaml": [
            {"code": "python_regius"},
            {"code": "boa_constrictor", "deprecated": True, "replaced_by": "boa_imperator"},
            {"code": "boa_imperator"},
        ]
    }

    assert _problems(data) == []


def test_the_shipped_catalogue_has_no_problems() -> None:
    found = validate()

    assert found.problems == []
    assert len(found.keys("species")) == 45


def test_the_seed_refuses_a_broken_catalogue_before_writing_anything(
    isolated_database: Path, tmp_path: Path
) -> None:
    upgrade_to_head()
    directory = tmp_path / "catalogue"
    shutil.copytree(SEED_DIR, directory)
    _rename(directory, "species_plant.yaml", "plant: taraxacum_officinale", "plant: no_such_plant")

    with session_scope() as session, pytest.raises(SeedError, match="no_such_plant") as error:
        load_seed(session, directory)

    assert "species_plant.yaml" in str(error.value)
    with session_scope() as session:
        assert session.scalar(select(Species)) is None


def test_the_validator_names_the_file_and_the_record(tmp_path: Path) -> None:
    root = tmp_path / "catalogue"
    shutil.copytree(CATALOGUE_DIR, root)
    _rename(root / "data", "genes.yaml", "code: clown", "code: Clown!")

    with pytest.raises(CatalogueError, match=r"genes\.yaml: python_regius\[\d+\] Clown: code"):
        validate(root)


# The bundle


def test_every_record_in_the_bundle_carries_its_key(tmp_path: Path) -> None:
    target = catalogue_bundle.build(tmp_path)
    with zipfile.ZipFile(target) as archive:
        document = json.loads(archive.read(catalogue_bundle.JSON_NAME))
    data = document["data"]

    assert document["manifest"]["format"] == 3
    assert all(row["key"] == row["code"] for row in data["species"])
    genes = {row["code"]: row for row in data["genes"]["python_regius"]}
    assert genes["desert_ghost"]["key"] == "python_regius.desert_ghost"
    assert data["gene_complexes"]["python_regius"][0]["key"].startswith("python_regius.")
    assert all("key" in row for row in data["combo_warnings"]["python_regius"])
    assert [row["key"] for row in data["gene_lines"]["python_regius"]["compatible"]] == [
        "python_regius.desert_ghost.bell.enhancer",
        "python_regius.desert_ghost.bell.nerd",
        "python_regius.desert_ghost.enhancer.nerd",
    ]
    assert data["species_bedding"]["python_regius"]["key"] == "python_regius"
    assert "key" not in data["species_photos"]["python_regius"]
    keyed = catalogue_keys.read({f"{stem}.yaml": rows for stem, rows in data.items()})
    assert keyed.all_keys() == validate().all_keys()


def test_a_key_dropped_since_the_previous_bundle_fails_the_build(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    previous = catalogue_bundle.build(tmp_path / "previous")
    root = tmp_path / "catalogue"
    shutil.copytree(CATALOGUE_DIR, root)
    path = root / "data" / "plants.yaml"
    plants = yaml.safe_load(path.read_text(encoding="utf-8"))
    path.write_text(yaml.safe_dump(plants[1:], allow_unicode=True), encoding="utf-8")
    photos = root / "data" / "plant_photos.yaml"
    pictures = yaml.safe_load(photos.read_text(encoding="utf-8"))
    pictures.pop(plants[0]["code"], None)
    photos.write_text(yaml.safe_dump(pictures, allow_unicode=True), encoding="utf-8")
    verdicts = root / "data" / "species_plant.yaml"
    rated = yaml.safe_load(verdicts.read_text(encoding="utf-8"))
    rated = {
        species: [row for row in rows if row["plant"] != plants[0]["code"]]
        for species, rows in rated.items()
    }
    verdicts.write_text(yaml.safe_dump(rated, allow_unicode=True), encoding="utf-8")

    dropped = catalogue_bundle.dropped_keys(previous, root)

    assert f"plant {plants[0]['code']}" in dropped
    assert all(line.startswith(("plant ", "species_plant ")) for line in dropped)
    assert catalogue_bundle.dropped_keys(previous) == []
    assert catalogue_bundle.main(["--out", str(tmp_path / "out"), "--previous", str(previous)]) == 0
    capsys.readouterr()


def test_a_bundle_from_before_the_keys_has_none_to_lose(tmp_path: Path) -> None:
    old = tmp_path / "old.zip"
    with zipfile.ZipFile(old, "w") as archive:
        archive.writestr(
            catalogue_bundle.JSON_NAME,
            json.dumps({"manifest": {"format": 1}, "data": {"species": [{"code": "gone"}]}}),
        )

    assert catalogue_bundle.dropped_keys(old) == []


# The sync ids of what the keeper records


def test_every_way_of_writing_a_row_gives_it_a_sync_id(seeded_session: Session) -> None:
    room = Room(name="Room A47")
    seeded_session.add(room)
    seeded_session.flush()
    seeded_session.execute(insert(Room), [{"name": "Room B47"}, {"name": "Room C47"}])
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    male = Animal(uid="PR-0101", species_id=species.id, sex=Sex.MALE, status=AnimalStatus.BREEDING)
    female = Animal(
        uid="PR-0102", species_id=species.id, sex=Sex.FEMALE, status=AnimalStatus.BREEDING
    )
    seeded_session.add_all([male, female])
    seeded_session.flush()
    pairing = create_pairing(seeded_session, male, female)
    clutch = create_clutch(
        seeded_session, female, date(2026, 5, 1), eggs_total=6, eggs_fertile=5, pairing=pairing
    )
    babies = hatch(seeded_session, clutch, count=5, hatched_on=date(2026, 6, 30))
    apply_housing(seeded_session, _document())
    seeded_session.flush()

    assert len(babies) == 5
    connection = seeded_session.connection()
    for table in tables_in(SyncCategory.SYNCED):
        values = [row[0] for row in connection.exec_driver_sql(f'SELECT sync_id FROM "{table}"')]  # noqa: S608
        assert len(values) == len(set(values)), table
        assert all(UUID4.match(value) for value in values), table
    rooms = connection.exec_driver_sql("SELECT COUNT(*) FROM room").scalar()
    assert rooms is not None and rooms >= 4


def test_a_row_written_as_text_without_a_sync_id_is_refused(seeded_session: Session) -> None:
    with pytest.raises(IntegrityError, match="sync_id"):
        seeded_session.execute(
            text("INSERT INTO room (name, created_at, updated_at) VALUES ('X', :now, :now)"),
            {"now": NOW},
        )


def test_a_backup_keeps_every_sync_id(seeded_session: Session, tmp_path: Path) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    seeded_session.add(Animal(uid="PR-0201", species_id=species.id, sex=Sex.FEMALE))
    seeded_session.commit()
    original = _all_sync_ids(seeded_session.connection())
    settings = Settings(
        database_path=get_settings().database_path,
        backup_path=tmp_path / "backup",
        backup_keep_days=14,
    )

    result = perform_backup(settings)

    assert result.ok, result.error
    assert result.path is not None
    with sqlite3.connect(result.path) as copy:
        copied = {
            table: sorted(row[0] for row in copy.execute(f'SELECT sync_id FROM "{table}"'))  # noqa: S608
            for table in original
        }
    assert copied == original


def _all_sync_ids(connection: Any) -> dict[str, list[str]]:  # noqa: ANN401
    return {
        table: sorted(
            row[0]
            for row in connection.exec_driver_sql(f'SELECT sync_id FROM "{table}"')  # noqa: S608
        )
        for table, category in REGISTRY.items()
        if category is not SyncCategory.LOCAL_ONLY
    }


@pytest.fixture
def second_install(tmp_path: Path, template_database: Path) -> Iterator[Engine]:
    path = tmp_path / "second.db"
    shutil.copyfile(template_database, path)
    path.chmod(0o644)
    engine = create_database_engine(path)
    yield engine
    engine.dispose()


def test_an_export_brought_back_keeps_every_identity_and_gives_the_same_export(
    seeded_session: Session, second_install: Engine
) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    seeded_session.add(Animal(uid="PR-0301", species_id=species.id, sex=Sex.MALE))
    seeded_session.add(Room(name="Hadárna"))
    seeded_session.commit()
    moment = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
    first = io.BytesIO()
    data_export.write_export(seeded_session, first, moment)
    original = _all_sync_ids(seeded_session.connection())

    with sessionmaker(bind=second_install)() as session:
        data_export.read_export(session, io.BytesIO(first.getvalue()))
        session.commit()
        restored = _all_sync_ids(session.connection())
        again = io.BytesIO()
        data_export.write_export(session, again, moment)

    assert restored == original
    with zipfile.ZipFile(first) as one, zipfile.ZipFile(again) as two:
        for name in one.namelist():
            if name.startswith(data_export.JSON_DIR):
                assert one.read(name) == two.read(name), name


# The migration


# What an install of 0.0.72 holds: shipped rows and the keeper's own, one of
# each where the key is worked out differently. Columns not named take their
# defaults; :now is the same moment everywhere.
BEFORE_THE_IDENTITIES: tuple[str, ...] = (
    "INSERT INTO species (id, code, uid_prefix, source, customised, name_i18n, latin,"
    " feed_interval_juvenile_days, feed_interval_adult_days, created_at, updated_at) VALUES"
    " (1, 'python_regius', 'PR', 'builtin', 0, '{}', 'X', 7, 14, :now, :now),"
    " (2, 'my_snake', 'MS', 'own', 0, '{}', 'X', 7, 14, :now, :now)",
    "INSERT INTO gene (id, species_id, name, inheritance, wobble, super_wobble, source,"
    " customised, created_at, updated_at) VALUES"
    " (1, 1, 'Lavender Albino', 'recessive', 0, 0, 'builtin', 1, :now, :now),"
    " (2, 1, 'Desert Ghost', 'recessive', 0, 0, 'builtin', 0, :now, :now)",
    "INSERT INTO gene_line (id, gene_id, name, source, customised, created_at, updated_at)"
    " VALUES (1, 2, 'Bell', 'builtin', 0, :now, :now), (2, 2, 'NERD', 'builtin', 0, :now, :now)",
    "INSERT INTO gene_line_compatible (id, line_a_id, line_b_id, confidence, source, customised,"
    " created_at, updated_at) VALUES (1, 1, 2, 'low', 'builtin', 0, :now, :now)",
    "INSERT INTO named_combo (id, gene_a_id, gene_b_id, name, source, customised, created_at,"
    " updated_at) VALUES (1, 1, 2, 'Odd', 'builtin', 0, :now, :now)",
    "INSERT INTO species_diet (id, species_id, food_group, role, source, customised, created_at,"
    " updated_at) VALUES (1, 1, 'rodent', 'staple', 'builtin', 0, :now, :now),"
    " (2, 2, 'rodent', 'staple', 'own', 0, :now, :now)",
    "INSERT INTO enclosure (id, name, kind, created_at, updated_at)"
    " VALUES (1, 'Box 1', 'rack_box', :now, :now)",
    "INSERT INTO climate_target (id, species_id, enclosure_id, role, season, created_at,"
    " updated_at) VALUES (1, 1, NULL, 'temp_warm', 'year_round', :now, :now),"
    " (2, NULL, 1, 'temp_warm', 'year_round', :now, :now)",
    "INSERT INTO animal (id, uid, species_id, sex, hatch_precision, origin, status, version,"
    " created_at, updated_at) VALUES"
    " (1, 'PR-0001', 1, 'F', 'unknown', 'own', 'breeding', 1, :now, :now),"
    " (2, 'PR-0002', 1, 'F', 'unknown', 'own', 'breeding', 1, :now, :now),"
    " (3, 'PR-0003', 1, 'F', 'unknown', 'own', 'breeding', 1, :now, :now)",
    "INSERT INTO animal_gene (animal_id, gene_id, zygosity, line_id, line_verified, created_at,"
    " updated_at) VALUES (1, 2, 'visual', 1, 1, :now, :now)",
    "INSERT INTO event (animal_id, type, ts, payload, created_at, updated_at)"
    " VALUES (1, 'weight', :now, '{\"grams\": 1500}', :now, :now)",
    "INSERT INTO seed_dismissal (kind, key, created_at, updated_at) VALUES"
    " ('species_diet', 'python_regius:fruit', :now, :now),"
    " ('plant', 'taraxacum_officinale', :now, :now)",
)


def _before_the_identities(engine: Engine) -> None:
    """Bring an empty file to 0017 and write what an install of then would hold."""
    command.upgrade(build_config(engine), "0017")
    with engine.begin() as connection:
        for statement in BEFORE_THE_IDENTITIES:
            connection.execute(text(statement), {"now": NOW})


def test_an_install_from_before_the_identities_gets_them_by_migration(
    isolated_database: Path,
) -> None:
    engine = get_engine()
    _before_the_identities(engine)

    upgrade_to_head()

    with engine.connect() as connection:
        keys = {
            table: dict(connection.exec_driver_sql(f'SELECT id, catalog_key FROM "{table}"').all())  # noqa: S608
            for table in (
                "species",
                "gene",
                "gene_line",
                "gene_line_compatible",
                "named_combo",
                "species_diet",
                "climate_target",
            )
        }
        dismissed = set(connection.exec_driver_sql("SELECT kind, key FROM seed_dismissal").all())
        identities = _identities(connection)
        synced = _all_sync_ids(connection)
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1

    assert keys == {
        "species": {1: "python_regius", 2: None},
        "gene": {1: "python_regius.lavender_albino", 2: "python_regius.desert_ghost"},
        "gene_line": {1: "python_regius.desert_ghost.bell", 2: "python_regius.desert_ghost.nerd"},
        "gene_line_compatible": {1: "python_regius.desert_ghost.bell.nerd"},
        "named_combo": {1: "python_regius.desert_ghost.lavender_albino"},
        "species_diet": {1: "python_regius.rodent", 2: None},
        "climate_target": {1: "python_regius.temp_warm.year_round", 2: None},
    }
    assert dismissed == {
        ("species_diet", "python_regius.fruit"),
        ("plant", "taraxacum_officinale"),
    }
    for table, rows in identities.items():
        for key, sync_id in rows.values():
            if key is None:
                assert UUID4.match(sync_id), table
            else:
                assert sync_id == sync_id_for(table, key)
    assert len(synced["animal"]) == len(set(synced["animal"])) == 3
    everything = [value for values in synced.values() for value in values]
    assert len(everything) == len(set(everything))


def test_the_migration_keys_a_whole_catalogue_as_the_seed_does(seeded_database: Path) -> None:
    """Going back to 0017 and forward again keys every shipped row as the seed did."""
    engine = get_engine()
    with engine.connect() as connection:
        seeded = _identities(connection)

    command.downgrade(build_config(engine), "0017")
    upgrade_to_head()

    # The complexes, the reported issues and the aliases came after 0017: the
    # seed brings those (tests/test_gene_complexes.py, tests/test_gene_aliases.py),
    # not this migration.
    later = {"gene_complex", "combo_warning", "gene_alias"}
    with engine.connect() as connection:
        again = _identities(connection)
    assert {table: rows for table, rows in again.items() if table not in later} == {
        table: rows for table, rows in seeded.items() if table not in later
    }


def test_the_identities_go_back_and_come_again(isolated_database: Path) -> None:
    engine = get_engine()
    _before_the_identities(engine)
    upgrade_to_head()

    command.downgrade(build_config(engine), "0017")

    with engine.connect() as connection:
        for table in REGISTRY:
            columns = _columns(connection, table)
            assert "sync_id" not in columns, table
            assert "catalog_key" not in columns, table
        dismissed = set(connection.exec_driver_sql("SELECT kind, key FROM seed_dismissal").all())
        kept = connection.exec_driver_sql("SELECT gene_id, line_id FROM animal_gene").all()
        animals = connection.exec_driver_sql("SELECT COUNT(*) FROM animal").scalar()
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    assert ("species_diet", "python_regius:fruit") in dismissed
    assert kept == [(2, 1)]
    assert animals == 3

    upgrade_to_head()
    with engine.connect() as connection:
        assert _columns(connection, "animal")["sync_id"] is True


def test_a_migration_that_would_leave_a_dangling_link_is_refused(
    isolated_database: Path,
) -> None:
    engine = get_engine()
    command.upgrade(build_config(engine), "0017")
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        connection.exec_driver_sql(
            "INSERT INTO event (animal_id, type, ts, payload, created_at, updated_at)"
            " VALUES (99, 'note', ?, '{}', ?, ?)",
            (NOW, NOW, NOW),
        )
        connection.commit()
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()

    with pytest.raises(Exception, match="links to rows that do not exist"):
        upgrade_to_head()

    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_sync_ids_of_catalogue_rows_are_the_same_everywhere() -> None:
    first = sync_id_for("species", "python_regius")

    assert first == str(
        uuid.uuid5(uuid.UUID("6f1c2a7e-4b8d-5e93-a1f0-3c7d9e2b5a14"), "species:python_regius")
    )
    assert first != sync_id_for("species_bedding", "python_regius")
    assert join("python_regius", "desert_ghost") == "python_regius.desert_ghost"
