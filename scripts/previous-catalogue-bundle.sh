#!/usr/bin/env bash
# Download the catalogue bundle of the release before a tag, for the build to compare with.
#
# The previous release is the one with the highest version below the tag that
# carries a herpkeeper-catalogue-*.zip; drafts and pre-releases do not count,
# and a release without a bundle (before v0.0.71) is passed over. With none at
# all - the first release - nothing is printed and the build has nothing to
# compare with.
#
# Needs the GitHub CLI with GH_TOKEN and GH_REPO set, as in a workflow.
#
# Usage: scripts/previous-catalogue-bundle.sh <dir> <tag>
# Prints the path of the downloaded zip on stdout, or nothing.
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: $0 <dir> <tag>" >&2
    exit 2
fi
dir="$1"
tag="$2"
pattern='^v[0-9]+\.[0-9]+\.[0-9]+$'

if [[ ! "${tag}" =~ ${pattern} ]]; then
    echo "error: ${tag} is not a release tag vMAJOR.MINOR.PATCH" >&2
    exit 2
fi

releases="$(gh release list --limit 200 --exclude-drafts --exclude-pre-releases \
    --json tagName --jq '.[].tagName')"

# Every release tag below this one, the highest first.
mapfile -t earlier < <(
    { printf '%s\n' "${releases}" | grep -E "${pattern}" || true; printf '%s\n' "${tag}"; } \
        | sort -u -V \
        | sed -n "/^${tag//./\\.}\$/q;p" \
        | sort -r -V
)

mkdir -p "${dir}"
for candidate in "${earlier[@]}"; do
    [[ -n "${candidate}" ]] || continue
    target="${dir}/${candidate}"
    mkdir -p "${target}"
    if gh release download "${candidate}" --pattern 'herpkeeper-catalogue-*.zip' \
        --dir "${target}" --clobber > /dev/null 2>&1; then
        bundle="$(find "${target}" -maxdepth 1 -name 'herpkeeper-catalogue-*.zip' -print -quit)"
        if [[ -n "${bundle}" ]]; then
            echo "previous release with a bundle: ${candidate}" >&2
            printf '%s\n' "${bundle}"
            exit 0
        fi
    fi
    echo "release ${candidate} has no catalogue bundle, looking further back" >&2
done

echo "no earlier release has a catalogue bundle" >&2
