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
edition that dropped a key the previous one published:

    python -m app.catalogue_bundle --out dist --previous herpkeeper-catalogue-2.0.0.zip
"""

from __future__ import annotations

import argparse
import json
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
EXTRA_FILES: Final[tuple[str, ...]] = ("README.md", "CHANGELOG.md")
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


def build(out: Path, root: Path = CATALOGUE_DIR) -> Path:
    """Write herpkeeper-catalogue-<version>.zip into a folder and return its path."""
    manifest = read_manifest(root)
    whole = document(manifest, root)
    text = json.dumps(whole, ensure_ascii=False, indent=1, default=_plain) + "\n"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{manifest.name}-{manifest.version}.zip"
    partial = target.with_suffix(".zip.part")
    with zipfile.ZipFile(partial, "w") as archive:
        _write(archive, JSON_NAME, text.encode("utf-8"))
        for name, path in _entries(manifest, root):
            _write(archive, name, path.read_bytes())
    # Written aside and moved into place, so a failed run leaves no half bundle.
    partial.replace(target)
    return target


def main(argv: list[str] | None = None) -> int:
    """Build the bundle from the command line."""
    parser = argparse.ArgumentParser(description="Pack the HerpKeeper catalogue into a zip.")
    parser.add_argument("--out", type=Path, default=Path("dist"), help="folder for the zip")
    parser.add_argument(
        "--previous",
        type=Path,
        default=None,
        help="the bundle of the previous edition; a key it has and this one lacks fails the build",
    )
    arguments = parser.parse_args(argv)
    try:
        if arguments.previous is not None:
            dropped = dropped_keys(arguments.previous)
            if dropped:
                sys.stderr.write(
                    "Keys published before and missing now (deprecate a record, never drop it):\n"
                )
                sys.stderr.writelines(f"  {key}\n" for key in dropped)
                return 1
        target = build(arguments.out)
    except CatalogueError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{target}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
