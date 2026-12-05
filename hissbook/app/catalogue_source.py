"""Where the catalogue lives, and what edition of it this is.

The catalogue - species, feeders, plants, substrates, supplements, their
pictures - is kept apart from the add-on in its own folder with its own
version, so that other apps can take it without taking the add-on. The folder
sits inside the add-on's own, because Home Assistant builds an add-on from its
folder alone and would never see one beside it.

The manifest says what the folder holds. It is checked when it is read: a
format this code does not know, a data file the manifest names that is not
there, or one that is there but not named, is refused rather than half read.
A catalogue that loads half its files is worse than one that does not load.

The data is checked as well, for its keys (app/catalogue_keys.py): every
record has one, spelled as a key may be and given once, and every key a record
names belongs to a record that is there.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import yaml

from app import catalogue_keys

# The folder beside app/, both in the repository and in the image.
CATALOGUE_DIR: Final[Path] = Path(__file__).resolve().parent.parent / "catalogue"
MANIFEST_FILE: Final[str] = "catalogue.yaml"
DATA_DIR: Final[Path] = CATALOGUE_DIR / "data"
ASSETS_DIR: Final[Path] = CATALOGUE_DIR / "assets"
# The layouts of the catalogue this code can read. Format 2 named every record
# by a key and referred to other records by theirs; format 3 makes a gene's
# complex a record of its own that the gene refers to.
FORMATS: Final[frozenset[int]] = frozenset({3})
ASSET_KINDS: Final[tuple[str, ...]] = ("species", "plants", "feeders", "substrates", "supplements")
VERSION_PATTERN: Final[re.Pattern[str]] = re.compile(r"^\d+\.\d+\.\d+$")


class CatalogueError(RuntimeError):
    """Raised when the catalogue folder does not hold what its manifest says."""


@dataclass(frozen=True)
class Manifest:
    """What the catalogue folder says about itself."""

    name: str
    version: str
    format: int
    license: str
    languages: tuple[str, ...]
    data: tuple[str, ...]
    assets: dict[str, str]

    def asset_dir(self, kind: str, root: Path = CATALOGUE_DIR) -> Path:
        """Return the folder the pictures of one kind are in."""
        return root / self.assets[kind]


def _text(raw: dict[str, Any], key: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        message = f"The catalogue manifest gives no {key}"
        raise CatalogueError(message)
    return value.strip()


def read_manifest(root: Path = CATALOGUE_DIR) -> Manifest:
    """Read and check the manifest of the catalogue in a folder."""
    path = root / MANIFEST_FILE
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        message = f"The catalogue manifest cannot be read: {path}"
        raise CatalogueError(message) from error
    if not isinstance(raw, dict):
        message = "The catalogue manifest is not a mapping"
        raise CatalogueError(message)

    version = _text(raw, "version")
    if not VERSION_PATTERN.match(version):
        message = f"The catalogue version is not MAJOR.MINOR.PATCH: {version}"
        raise CatalogueError(message)
    layout = raw.get("format")
    if layout not in FORMATS:
        message = f"The catalogue is in format {layout}, which this add-on cannot read"
        raise CatalogueError(message)

    data = raw.get("data")
    if not isinstance(data, list) or not data or not all(isinstance(n, str) for n in data):
        message = "The catalogue manifest lists no data files"
        raise CatalogueError(message)
    if len(set(data)) != len(data):
        message = "The catalogue manifest lists a data file twice"
        raise CatalogueError(message)
    folder = root / "data"
    listed = set(data)
    missing = sorted(name for name in listed if not (folder / name).is_file())
    unlisted = sorted(path.name for path in folder.glob("*.yaml") if path.name not in listed)
    if missing or unlisted:
        message = (
            f"The catalogue data does not match its manifest: missing {missing},"
            f" not listed {unlisted}"
        )
        raise CatalogueError(message)

    assets = raw.get("assets")
    if not isinstance(assets, dict) or set(assets) != set(ASSET_KINDS):
        message = f"The catalogue manifest must name the pictures of {', '.join(ASSET_KINDS)}"
        raise CatalogueError(message)
    for kind, relative in assets.items():
        if not isinstance(relative, str) or ".." in Path(relative).parts:
            message = f"The catalogue manifest points the {kind} pictures outside the catalogue"
            raise CatalogueError(message)
        if not (root / relative).is_dir():
            message = f"The catalogue has no folder for the {kind} pictures: {relative}"
            raise CatalogueError(message)

    languages = raw.get("languages")
    if not isinstance(languages, list) or not languages:
        message = "The catalogue manifest lists no languages"
        raise CatalogueError(message)

    return Manifest(
        name=_text(raw, "name"),
        version=version,
        format=int(layout),
        license=_text(raw, "license"),
        languages=tuple(str(language) for language in languages),
        data=tuple(data),
        assets={str(kind): str(relative) for kind, relative in assets.items()},
    )


def read_data(found: Manifest, root: Path = CATALOGUE_DIR) -> dict[str, Any]:
    """Return every data file the manifest lists, parsed, by file name."""
    data: dict[str, Any] = {}
    for name in found.data:
        path = root / "data" / name
        try:
            data[name] = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as error:
            message = f"The catalogue data cannot be read: {path}"
            raise CatalogueError(message) from error
    return data


def validate(root: Path = CATALOGUE_DIR) -> catalogue_keys.Catalogue:
    """Read a catalogue and refuse it if a key is missing, malformed, repeated or dangling.

    Each problem names the file and the record, so whoever edits the files can
    find it; all of them are reported at once.
    """
    found = catalogue_keys.read(read_data(read_manifest(root), root))
    if found.problems:
        raise CatalogueError(catalogue_keys.summary(found.problems))
    return found


@functools.cache
def manifest() -> Manifest:
    """Return the manifest of the catalogue the add-on ships, read once."""
    return read_manifest(CATALOGUE_DIR)


def version() -> str:
    """Return the edition of the shipped catalogue, for the screens and the log."""
    return manifest().version


__all__ = [
    "ASSETS_DIR",
    "ASSET_KINDS",
    "CATALOGUE_DIR",
    "DATA_DIR",
    "FORMATS",
    "MANIFEST_FILE",
    "CatalogueError",
    "Manifest",
    "manifest",
    "read_data",
    "read_manifest",
    "validate",
    "version",
]
