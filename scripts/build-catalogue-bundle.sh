#!/usr/bin/env bash
# Build herpkeeper-catalogue-<version>.zip the way CI does, on any machine with Docker.
#
# The zip is reproducible only for one Python and one zlib, so it is built in
# the add-on's own base image, taken from herpkeeper/Dockerfile together with
# the uv version pinned there. Nothing is read from the host's Python.
#
# Given the bundle of the previous release, the build is refused when this
# catalogue dropped one of its keys, went back in version, or changed without
# a new version (app/catalogue_bundle.py, edition_problems).
#
# Usage: scripts/build-catalogue-bundle.sh <output-dir> [<previous-bundle.zip>]
# Prints the path of the zip on stdout; progress and the checksum go to stderr.
set -euo pipefail

if [[ "$#" -lt 1 || "$#" -gt 2 ]]; then
    echo "usage: $0 <output-dir> [<previous-bundle.zip>]" >&2
    exit 2
fi
previous=()
if [[ "$#" -eq 2 && -n "$2" ]]; then
    if [[ ! -f "$2" ]]; then
        echo "error: the previous bundle is not a file: $2" >&2
        exit 2
    fi
    previous=(--volume "$(cd "$(dirname "$2")" && pwd)/$(basename "$2"):/previous.zip:ro")
fi

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dockerfile="${repo_root}/herpkeeper/Dockerfile"

base_image="$(sed -nE 's/^FROM[[:space:]]+(python:[^[:space:]]+)([[:space:]].*)?$/\1/p' \
    "${dockerfile}" | head -n1)"
uv_version="$(sed -nE 's#^FROM[[:space:]]+ghcr\.io/astral-sh/uv:([^[:space:]]+)[[:space:]]+AS[[:space:]]+uv$#\1#p' \
    "${dockerfile}" | head -n1)"
for name in base_image uv_version; do
    if [[ -z "${!name}" ]]; then
        echo "error: could not read ${name} from herpkeeper/Dockerfile" >&2
        exit 1
    fi
done

mkdir -p "$1"
out="$(cd "$1" && pwd)"

echo "base image ${base_image}, uv ${uv_version}" >&2

# The user of the host owns what is written, so the workspace stays removable.
name="$(docker run --rm \
    --user "$(id -u):$(id -g)" \
    --volume "${repo_root}/herpkeeper:/src:ro" \
    --volume "${repo_root}/scripts:/scripts:ro" \
    --volume "${out}:/out" \
    "${previous[@]}" \
    "${base_image}" \
    bash /scripts/catalogue-bundle-in-container.sh "${uv_version}" \
    "${previous[*]:+/previous.zip}")"

if [[ ! "${name}" =~ ^herpkeeper-catalogue-[0-9]+\.[0-9]+\.[0-9]+\.zip$ ]]; then
    echo "error: unexpected bundle name: ${name}" >&2
    exit 1
fi

bundle="${out}/${name}"
echo "sha256 $(sha256sum "${bundle}" | cut -d' ' -f1)" >&2
printf '%s\n' "${bundle}"
