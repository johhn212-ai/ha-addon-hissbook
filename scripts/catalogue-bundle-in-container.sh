#!/usr/bin/env bash
# Build the catalogue bundle inside the add-on's base image.
#
# Not meant to be run by hand: scripts/build-catalogue-bundle.sh starts it in a
# container. It expects the add-on folder at /src (read-only is fine) and an
# empty or existing /out it may write to.
#
# The bundle is built twice and the two zips must be identical, byte for byte.
# Only the second part of "reproducible" can be tested here: the bytes of a
# deflate stream also depend on the zlib that wrote them, which is why the
# build runs in the image the add-on itself ships in.
#
# With the path of the previous release's bundle, the first build is checked
# against it (--previous) and refused when it may not follow it.
#
# Usage: catalogue-bundle-in-container.sh <uv-version> [<previous-bundle.zip>]
# Prints the file name of the zip it wrote to /out, and nothing else, on stdout.
set -euo pipefail

if [[ "$#" -lt 1 || "$#" -gt 2 ]]; then
    echo "usage: $0 <uv-version> [<previous-bundle.zip>]" >&2
    exit 2
fi
uv_version="$1"
against=()
if [[ "$#" -eq 2 && -n "$2" ]]; then
    against=(--previous "$2")
fi

export HOME=/tmp
export PYTHONDONTWRITEBYTECODE=1
export UV_PROJECT_ENVIRONMENT=/tmp/venv
export UV_NO_CACHE=1
# The interpreter of the image, never a downloaded one with a zlib of its own.
export UV_PYTHON_DOWNLOADS=never
UV_PYTHON="$(command -v python)"
export UV_PYTHON

cd /src

python -m pip install --quiet --disable-pip-version-check --no-warn-script-location \
    --user "uv==${uv_version}" >&2
python -m uv sync --frozen --no-dev --quiet >&2

work="$(mktemp -d)"
first="$("${UV_PROJECT_ENVIRONMENT}/bin/python" -m app.catalogue_bundle --out "${work}/first" \
    "${against[@]}")"
second="$("${UV_PROJECT_ENVIRONMENT}/bin/python" -m app.catalogue_bundle --out "${work}/second")"

if [[ "${first##*/}" != "${second##*/}" ]] || ! cmp --quiet "${first}" "${second}"; then
    echo "error: two builds of the same catalogue gave different bundles" >&2
    exit 1
fi

"${UV_PROJECT_ENVIRONMENT}/bin/python" - "${first}" >&2 <<'PYTHON'
"""Refuse a bundle that is damaged or has no catalogue.json."""
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as archive:
    damaged = archive.testzip()
    if damaged is not None:
        raise SystemExit(f"error: {damaged} in the bundle is damaged")
    if "catalogue.json" not in archive.namelist():
        raise SystemExit("error: the bundle has no catalogue.json")
PYTHON

mkdir -p /out
cp "${first}" /out/
printf '%s\n' "${first##*/}"
