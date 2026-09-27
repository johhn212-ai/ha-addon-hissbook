#!/usr/bin/env bash
# Re-extract the source strings, merge them into every catalogue and compile them.
# Run this after adding or changing a translatable string, then fill in the gaps
# the merge leaves in herpkeeper/app/locales/<language>/LC_MESSAGES/messages.po.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}/herpkeeper"

version="$(sed -nE 's/^version[[:space:]]*=[[:space:]]*"([^"]+)".*/\1/p' pyproject.toml | head -n1)"

backup="$(mktemp -d)"
trap 'rm -rf "${backup}"' EXIT
for catalogue in app/locales/messages.pot app/locales/*/LC_MESSAGES/messages.po; do
    [ -f "${catalogue}" ] || continue
    mkdir -p "${backup}/$(dirname "${catalogue}")"
    cp "${catalogue}" "${backup}/${catalogue}"
done

uv run pybabel extract \
    --mapping-file babel.cfg \
    --keywords _ \
    --keywords N_ \
    --no-location \
    --project HerpKeeper \
    --version "${version}" \
    --copyright-holder "HerpKeeper contributors" \
    --output-file app/locales/messages.pot \
    .

for catalogue in app/locales/*/LC_MESSAGES/messages.po; do
    language="$(basename "$(dirname "$(dirname "${catalogue}")")")"
    uv run pybabel update \
        --input-file app/locales/messages.pot \
        --output-dir app/locales \
        --locale "${language}" \
        --no-fuzzy-matching \
        --ignore-obsolete
done

# Every run stamps a fresh POT-Creation-Date, so an untouched catalogue would
# still come out modified. Keep the committed file whenever that stamp is the
# only difference, and otherwise drop the blank line pybabel leaves at the end.
uv run python - "${backup}" <<'PYTHON'
import sys
from pathlib import Path

STAMP = '"POT-Creation-Date:'
backup_root = Path(sys.argv[1])


def without_stamp(text: str) -> str:
    kept = [line for line in text.splitlines(keepends=True) if not line.startswith(STAMP)]
    return "".join(kept).rstrip("\n")


catalogues = [
    Path("app/locales/messages.pot"),
    *sorted(Path("app/locales").glob("*/LC_MESSAGES/messages.po")),
]
for catalogue in catalogues:
    previous = backup_root / catalogue
    current = catalogue.read_text(encoding="utf-8")
    if previous.is_file():
        earlier = previous.read_text(encoding="utf-8")
        if without_stamp(earlier) == without_stamp(current):
            catalogue.write_text(earlier, encoding="utf-8")
            continue
    catalogue.write_text(current.rstrip("\n") + "\n", encoding="utf-8")
PYTHON

uv run pybabel compile --directory app/locales --statistics

echo
echo "Now fill in any empty msgstr entries, then run: uv run pytest tests/test_translations.py"
