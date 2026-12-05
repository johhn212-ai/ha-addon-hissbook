"""The catalogue as a package of its own: its manifest, its version and its bundle.

The manifest is checked because a reader that trusts it blindly would load
half a catalogue. The bundle is checked for carrying exactly what the folder
holds, parsed the way the seed parses it, and for coming out byte for byte
the same from the same catalogue.
"""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from http import HTTPStatus
from pathlib import Path

import pytest
import yaml

from app import catalogue_bundle, catalogue_source, seeding
from app.catalogue_source import (
    ASSET_KINDS,
    CATALOGUE_DIR,
    DATA_DIR,
    MANIFEST_FILE,
    CatalogueError,
    read_manifest,
)
from app.db import session_scope
from app.migrate import upgrade_to_head
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "catalogue"
    shutil.copytree(CATALOGUE_DIR, root)
    return root


def _rewrite(root: Path, **changes: object) -> None:
    path = root / MANIFEST_FILE
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw.update(changes)
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")


# The manifest


def test_the_shipped_manifest_describes_the_folder() -> None:
    manifest = read_manifest()

    assert manifest.name == "herpkeeper-catalogue"
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest.version)
    assert manifest.format in catalogue_source.FORMATS
    assert manifest.license == "Apache-2.0"
    assert set(manifest.languages) == {"cs", "en"}
    assert {path.name for path in DATA_DIR.glob("*.yaml")} == set(manifest.data)
    for kind in ASSET_KINDS:
        assert manifest.asset_dir(kind).is_dir(), kind


def test_the_manifest_lists_the_files_in_the_order_the_seed_reads_them() -> None:
    """A reader that follows the manifest applies a species before what refers to it."""
    source = Path(seeding.__file__).read_text(encoding="utf-8")
    names = {
        constant: value
        for constant, value in vars(seeding).items()
        if constant.endswith("_FILE") and isinstance(value, str) and value.endswith(".yaml")
    }
    body = source[source.index("def load_seed(") :]
    order = [
        names[constant]
        for constant in re.findall(r"_read\(([A-Z_]+_FILE)", body)
        if constant in names
    ]
    seen: list[str] = []
    for name in order:
        if name not in seen:
            seen.append(name)

    assert tuple(seen) == read_manifest().data


def test_the_seed_reads_its_data_and_pictures_from_the_catalogue() -> None:
    assert seeding.SEED_DIR == DATA_DIR
    assert seeding.PHOTOS_DIR == catalogue_source.ASSETS_DIR / "species"
    assert seeding.PRODUCT_PICTURES_DIR == catalogue_source.ASSETS_DIR / "supplements"


def test_a_format_the_add_on_does_not_know_is_refused(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _rewrite(root, format=1)

    with pytest.raises(CatalogueError, match="format 1"):
        read_manifest(root)


def test_a_version_that_is_not_semver_is_refused(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _rewrite(root, version="2026-09")

    with pytest.raises(CatalogueError, match=r"MAJOR\.MINOR\.PATCH"):
        read_manifest(root)


def test_a_data_file_the_manifest_names_must_be_there(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    (root / "data" / "plants.yaml").unlink()

    with pytest.raises(CatalogueError, match=r"missing \['plants\.yaml'\]"):
        read_manifest(root)


def test_a_data_file_the_manifest_does_not_name_is_refused(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    (root / "data" / "stray.yaml").write_text("{}\n", encoding="utf-8")

    with pytest.raises(CatalogueError, match=r"not listed \['stray\.yaml'\]"):
        read_manifest(root)


def test_pictures_cannot_be_pointed_outside_the_catalogue(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    raw = yaml.safe_load((root / MANIFEST_FILE).read_text(encoding="utf-8"))
    raw["assets"]["species"] = "../elsewhere"
    (root / MANIFEST_FILE).write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(CatalogueError, match="outside the catalogue"):
        read_manifest(root)


def test_a_manifest_that_cannot_be_read_is_refused(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    (root / MANIFEST_FILE).write_text("[not, a, mapping]\n", encoding="utf-8")

    with pytest.raises(CatalogueError, match="not a mapping"):
        read_manifest(root)


def test_the_seed_refuses_a_catalogue_that_does_not_match_its_manifest(
    isolated_database: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = _copy(tmp_path)
    _rewrite(root, format=9)
    catalogue_source.manifest.cache_clear()
    monkeypatch.setattr(catalogue_source, "manifest", lambda: catalogue_source.read_manifest(root))
    monkeypatch.setattr(seeding, "manifest", catalogue_source.manifest)
    upgrade_to_head()

    with session_scope() as session, pytest.raises(seeding.SeedError, match="format 9"):
        seeding.load_seed(session)
    assert isolated_database.exists()


# The bundle


def test_the_bundle_carries_the_whole_catalogue(tmp_path: Path) -> None:
    target = catalogue_bundle.build(tmp_path / "dist")
    manifest = read_manifest()

    assert target.name == f"herpkeeper-catalogue-{manifest.version}.zip"
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
        document = json.loads(archive.read(catalogue_bundle.JSON_NAME))

    assert MANIFEST_FILE in names
    assert {f"data/{name}" for name in manifest.data} <= names
    for kind in ASSET_KINDS:
        for path in manifest.asset_dir(kind).rglob("*"):
            if path.is_file():
                assert path.relative_to(CATALOGUE_DIR).as_posix() in names
    assert {"README.md", "CHANGELOG.md", "LICENSE"} <= names
    assert document["manifest"]["version"] == manifest.version
    assert document["manifest"]["data"] == [Path(name).stem for name in manifest.data]
    species = yaml.safe_load((DATA_DIR / "species.yaml").read_text(encoding="utf-8"))
    # Each record as the file has it, and its key besides.
    keyed = [{**row, "key": row["code"]} for row in species]
    assert document["data"]["species"] == json.loads(json.dumps(keyed, default=str))


def test_the_same_catalogue_gives_the_same_bundle(tmp_path: Path) -> None:
    first = catalogue_bundle.build(tmp_path / "one")
    second = catalogue_bundle.build(tmp_path / "two")

    assert first.read_bytes() == second.read_bytes()
    assert not list((tmp_path / "one").glob("*.part"))


def test_the_bundle_is_built_from_the_command_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert catalogue_bundle.main(["--out", str(tmp_path)]) == 0

    written = Path(capsys.readouterr().out.strip())
    assert written.is_file()
    assert written.parent == tmp_path


# The screens


def test_the_pictures_are_served_from_the_catalogue(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        drawing = client.get("/catalogue-assets/substrates/soil_sand.svg")
        gone = client.get("/static/substrates/soil_sand.svg")
        page = client.get("/catalogue/substrates")

    assert drawing.status_code == HTTPStatus.OK
    assert gone.status_code == HTTPStatus.NOT_FOUND
    assert 'src="/catalogue-assets/substrates/' in page.text


def test_the_catalogue_says_which_edition_it_is(build_client: ClientFactory) -> None:
    version = catalogue_source.version()
    with build_client(CZECH) as client:
        catalogue = client.get("/catalogue")
        data = client.get("/data")

    assert f"Katalog {version}" in catalogue.text
    assert f"verzi {version}" in data.text
