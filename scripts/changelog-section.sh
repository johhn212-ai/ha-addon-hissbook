#!/usr/bin/env bash
# Print the body of one version's section of the add-on changelog, without its heading.
# Used for the text of the GitHub release.
# Usage: scripts/changelog-section.sh <version> [changelog-file]
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "$#" -lt 1 || "$#" -gt 2 ]]; then
    echo "usage: $0 <version> [changelog-file]" >&2
    exit 2
fi
version="$1"
changelog="${2:-${repo_root}/herpkeeper/CHANGELOG.md}"

if [[ ! -f "${changelog}" ]]; then
    echo "error: no changelog at ${changelog}" >&2
    exit 1
fi

section="$(awk -v version="${version}" '
    $1 == "##" && $2 == version { found = 1; next }
    found && $1 == "##" { exit }
    found { print }
' "${changelog}" | sed '/./,$!d')"

if [[ -z "${section}" ]]; then
    echo "error: the changelog has no text for version ${version}" >&2
    exit 1
fi

printf '%s\n' "${section}"
