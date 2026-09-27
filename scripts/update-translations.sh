#!/usr/bin/env bash
# Re-extract the source strings, merge them into every catalogue and compile them.
# Run this after adding or changing a translatable string, then fill in the gaps
# the merge leaves in herpkeeper/app/locales/<language>/LC_MESSAGES/messages.po.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}/herpkeeper"

version="$(sed -nE 's/^version[[:space:]]*=[[:space:]]*"([^"]+)".*/\1/p' pyproject.toml | head -n1)"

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

uv run pybabel compile --directory app/locales --statistics

echo
echo "Now fill in any empty msgstr entries, then run: uv run pytest tests/test_translations.py"
