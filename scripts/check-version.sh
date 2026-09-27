#!/usr/bin/env bash
# Verify that the add-on version is declared identically in every place that carries it.
# Usage: scripts/check-version.sh [expected-version]
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

config_version="$(sed -nE 's/^version:[[:space:]]*"?([^"[:space:]]+)"?[[:space:]]*$/\1/p' \
    "${repo_root}/herpkeeper/config.yaml" | head -n1)"
pyproject_version="$(sed -nE 's/^version[[:space:]]*=[[:space:]]*"([^"]+)".*/\1/p' \
    "${repo_root}/herpkeeper/pyproject.toml" | head -n1)"
package_version="$(sed -nE 's/^__version__[^"]*"([^"]+)".*/\1/p' \
    "${repo_root}/herpkeeper/app/__init__.py" | head -n1)"

status=0

for name in config_version pyproject_version package_version; do
    if [[ -z "${!name}" ]]; then
        echo "error: could not read ${name}" >&2
        status=1
    fi
done

if [[ "${status}" -ne 0 ]]; then
    exit "${status}"
fi

echo "herpkeeper/config.yaml      ${config_version}"
echo "herpkeeper/pyproject.toml   ${pyproject_version}"
echo "herpkeeper/app/__init__.py  ${package_version}"

if [[ "${config_version}" != "${pyproject_version}" || "${config_version}" != "${package_version}" ]]; then
    echo "error: version declarations differ" >&2
    exit 1
fi

if [[ "$#" -ge 1 ]]; then
    echo "expected                    $1"
    if [[ "${config_version}" != "$1" ]]; then
        echo "error: declared version does not match the expected version" >&2
        exit 1
    fi
fi

echo "version check passed"
