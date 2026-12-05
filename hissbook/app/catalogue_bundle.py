"""Pack the catalogue for apps other than the add-on.

A web or phone app will not be written in Python and should not have to read
twenty YAML files the way the seed does. The bundle gives it one JSON file
with the manifest and every data file already parsed, next to the original
YAML and the pictures, in a zip named after the catalogue's version:

    python -m app.catalogue_bundle --out dist

The zip is reproducible: the same catalogue gives the same bytes, so a
published bundle can be checked against the repository.

Every record in the JSON carries its key, `key`, worked out the way the add-on
works it out (app/catalogue_keys.py), so another app does not have to know the
rule. A catalogue with a key missing, repeated or pointing nowhere is not
packed. Given the bundle of the previous edition, the build also refuses an
edition that dropped a key the previous one published, one whose version went
back or whose format changed without a new MAJOR, one that changed anything
under the version the previous bundle already carries, and one whose version
the catalogue's changelog does not describe:

    python -m app.catalogue_bundle --out dist --previous herpkeeper-catalogue-2.0.0.zip

A bundle is named by its version, so two different files under one name would
leave a reader unable to tell which one they hold. CI runs the build with the
bundle of the latest release (scripts/previous-catalogue-bundle.sh).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final

from app import catalogue_keys
from app.catalogue_source import (
    CATALOGUE_DIR,
    MANIFEST_FILE,
    CatalogueError,
    Manifest,
    read_data,
    read_manifest,
)

# A fixed moment for every entry, so the zip depends on the files alone.
ZIP_MOMENT: Final[tuple[int, int, int, int, int, int]] = (1980, 1, 1, 0, 0, 0)
JSON_NAME: Final[str] = "catalogue.json"
EXTRA_FILES: Final[tuple[str, ...]] = ("README.md", "CHANGELOG.md", "LICENSE")
# The first format whose records have keys; an older bundle has none to compare.
FIRST_KEYED_FORMAT: Final[int] = 2


def _plain(value: Any) -> Any:  # noqa: ANN401
    """Write the few YAML values JSON has no type for as text."""
    if isinstance(value, datetime | date):
        return value.isoformat()
    message = f"The catalogue holds a value JSON cannot carry: {value!r}"
    raise TypeError(message)


def document(manifest: Manifest, root: Path = CATALOGUE_DIR) -> dict[str, Any]:
    """Return the whole catalogue as one document: the manifest and every data file.

    Each record carries its key. A catalogue whose keys are wrong is refused.
    """
    parsed = read_data(manifest, root)
    found = catalogue_keys.problems(parsed)
    if found:
        raise CatalogueError(catalogue_keys.summary(found))
    catalogue_keys.with_keys(parsed)
    data = {Path(name).stem: parsed[name] for name in manifest.data}
    return {
        "manifest": {
            "name": manifest.name,
            "version": manifest.version,
            "format": manifest.format,
            "license": manifest.license,
            "languages": list(manifest.languages),
            "data": [Path(name).stem for name in manifest.data],
            "assets": manifest.assets,
        },
        "data": data,
    }


def _published(bundle: Path) -> catalogue_keys.Catalogue | None:
    """Return the records a published bundle holds, or None if its format has no keys."""
    try:
        with zipfile.ZipFile(bundle) as archive:
            whole = json.loads(archive.read(JSON_NAME))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        message = f"The previous bundle cannot be read: {bundle}"
        raise CatalogueError(message) from error
    if int(whole["manifest"]["format"]) < FIRST_KEYED_FORMAT:
        return None
    return catalogue_keys.read({f"{stem}.yaml": content for stem, content in whole["data"].items()})


def _version(text: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in text.split("."))
    return major, minor, patch


def _previous_entries(bundle: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Return the manifest a published bundle names and every file it holds, by name."""
    try:
        with zipfile.ZipFile(bundle) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        whole = json.loads(files[JSON_NAME])
        manifest = whole["manifest"]
    except (OSError, KeyError, ValueError, TypeError, zipfile.BadZipFile) as error:
        message = f"The previous bundle cannot be read: {bundle}"
        raise CatalogueError(message) from error
    if not isinstance(manifest, dict):
        message = f"The previous bundle has no manifest: {bundle}"
        raise CatalogueError(message)
    return manifest, files


def _described(version: str, root: Path) -> bool:
    """Whether the catalogue's changelog has a section for a version."""
    path = root / "CHANGELOG.md"
    if not path.is_file():
        return False
    pattern = re.compile(rf"^## {re.escape(version)}\s*$", re.MULTILINE)
    return bool(pattern.search(path.read_text(encoding="utf-8")))


def edition_problems(previous: Path, root: Path = CATALOGUE_DIR) -> list[str]:
    """Return why this catalogue may not be published after the previous bundle; empty if it may.

    - a key the previous edition published is gone (deprecate a record, never drop it);
    - the version went back, or the format changed without a new MAJOR;
    - anything changed - data, pictures, README, changelog or the way the JSON
      is written - while the version stayed the one the previous bundle carries;
    - the version is not described in the catalogue's changelog.
    """
    manifest = read_manifest(root)
    earlier, files = _previous_entries(previous)
    found = [f"key dropped: {key}" for key in dropped_keys(previous, root)]
    try:
        before = str(earlier["version"])
        before_format = int(earlier["format"])
        old = _version(before)
    except (KeyError, TypeError, ValueError):
        found.append(f"the previous bundle names no MAJOR.MINOR.PATCH version: {previous}")
        return found
    new = _version(manifest.version)
    if new < old:
        found.append(f"the version went back from {before} to {manifest.version}")
    if manifest.format != before_format and new[0] <= old[0]:
        found.append(
            f"the format changed from {before_format} to {manifest.format}"
            f" without a new MAJOR version (still {manifest.version})"
        )
    if new == old and contents(manifest, root) != files:
        found.append(
            f"the catalogue changed but its version is still {manifest.version}:"
            " raise it and describe it in catalogue/CHANGELOG.md"
        )
    if not _described(manifest.version, root):
        found.append(f"catalogue/CHANGELOG.md has no section for {manifest.version}")
    return found


def dropped_keys(previous: Path, root: Path = CATALOGUE_DIR) -> list[str]:
    """Return the keys the previous bundle published and this catalogue no longer has.

    A bundle of a format before keys existed has none to lose.
    """
    earlier = _published(previous)
    if earlier is None:
        return []
    current = catalogue_keys.read(read_data(read_manifest(root), root))
    return catalogue_keys.vanished(earlier, current)


def _entries(manifest: Manifest, root: Path) -> list[tuple[str, Path]]:
    """Every file the bundle carries besides the JSON, as (name in the zip, path)."""
    found = [(MANIFEST_FILE, root / MANIFEST_FILE)]
    found += [(f"data/{name}", root / "data" / name) for name in manifest.data]
    for relative in manifest.assets.values():
        folder = root / relative
        found += [
            (path.relative_to(root).as_posix(), path)
            for path in folder.rglob("*")
            if path.is_file()
        ]
    found += [(name, root / name) for name in EXTRA_FILES if (root / name).is_file()]
    return sorted(found)


def _write(archive: zipfile.ZipFile, name: str, content: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=ZIP_MOMENT)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def contents(manifest: Manifest, root: Path = CATALOGUE_DIR) -> dict[str, bytes]:
    """Return every file the bundle holds, by its name in the zip, the JSON first."""
    whole = document(manifest, root)
    text = json.dumps(whole, ensure_ascii=False, indent=1, default=_plain) + "\n"
    found = {JSON_NAME: text.encode("utf-8")}
    found.update((name, path.read_bytes()) for name, path in _entries(manifest, root))
    return found


def build(out: Path, root: Path = CATALOGUE_DIR) -> Path:
    """Write herpkeeper-catalogue-<version>.zip into a folder and return its path."""
    manifest = read_manifest(root)
    files = contents(manifest, root)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{manifest.name}-{manifest.version}.zip"
    partial = target.with_suffix(".zip.part")
    with zipfile.ZipFile(partial, "w") as archive:
        for name, content in files.items():
            _write(archive, name, content)
    # Written aside and moved into place, so a failed run leaves no half bundle.
    partial.replace(target)
    return target


def main(argv: list[str] | None = None) -> int:
    """Build the bundle from the command line."""
    parser = argparse.ArgumentParser(description="Pack the HissBook catalogue into a zip.")
    parser.add_argument("--out", type=Path, default=Path("dist"), help="folder for the zip")
    parser.add_argument(
        "--previous",
        type=Path,
        default=None,
        help=(
            "the bundle of the previous edition: a dropped key, a version gone back or"
            " a change under an unchanged version fails the build"
        ),
    )
    arguments = parser.parse_args(argv)
    try:
        if arguments.previous is not None:
            found = edition_problems(arguments.previous)
            if found:
                sys.stderr.write(
                    f"This catalogue cannot follow {arguments.previous.name}"
                    " (a key is never dropped: deprecate the record):\n"
                )
                sys.stderr.writelines(f"  {problem}\n" for problem in found)
                return 1
        target = build(arguments.out)
    except CatalogueError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{target}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
