"""A new edition of the catalogue against the bundle of the previous release (T52).

A bundle is named by the catalogue's version, so an edition that changed
anything under the version already published, went back in version, changed
its format without a new MAJOR or dropped a published key may not be packed.
CI builds every release against the previous release's bundle.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
import yaml

from app import catalogue_bundle
from app.catalogue_source import CATALOGUE_DIR, read_manifest

REPOSITORY = Path(__file__).resolve().parents[2]
# The scripts and the workflow are outside the add-on folder: CI has them, a
# container that mounts the add-on alone does not.
needs_repository = pytest.mark.skipif(
    not (REPOSITORY / "scripts").is_dir(), reason="the add-on folder without its repository"
)


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "catalogue"
    shutil.copytree(CATALOGUE_DIR, root)
    return root


def _set_version(root: Path, version: str) -> None:
    path = root / "catalogue.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        re.sub(r"^version: .*$", f"version: {version}", text, count=1, flags=re.MULTILINE),
        encoding="utf-8",
    )


def _describe(root: Path, version: str) -> None:
    path = root / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("\n## ", f"\n## {version}\n\n- Test.\n\n## ", 1), encoding="utf-8")


def _rename_a_gene(root: Path) -> None:
    path = root / "data" / "genes.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("name: Pastel\n", "name: Pastel Yellow\n", 1),
        encoding="utf-8",
    )


@pytest.fixture(scope="module")
def published(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The bundle of the shipped catalogue, as the previous release would hold it."""
    return catalogue_bundle.build(tmp_path_factory.mktemp("previous"))


def test_the_same_catalogue_may_follow_itself(published: Path) -> None:
    assert catalogue_bundle.edition_problems(published) == []


def test_a_change_under_the_published_version_is_refused(published: Path, tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _rename_a_gene(root)

    found = catalogue_bundle.edition_problems(published, root)

    version = read_manifest(root).version
    assert found == [
        f"the catalogue changed but its version is still {version}:"
        " raise it and describe it in catalogue/CHANGELOG.md"
    ]


def test_a_change_to_the_changelog_alone_still_needs_a_version(
    published: Path, tmp_path: Path
) -> None:
    root = _copy(tmp_path)
    path = root / "CHANGELOG.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nA typo fixed.\n", encoding="utf-8")

    found = catalogue_bundle.edition_problems(published, root)

    assert any("its version is still" in problem for problem in found)


def test_a_raised_version_must_be_in_the_changelog(published: Path, tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _rename_a_gene(root)
    _set_version(root, "9.9.9")

    assert catalogue_bundle.edition_problems(published, root) == [
        "catalogue/CHANGELOG.md has no section for 9.9.9"
    ]

    _describe(root, "9.9.9")

    assert catalogue_bundle.edition_problems(published, root) == []


def test_a_version_that_goes_back_is_refused(published: Path, tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _set_version(root, "0.0.1")
    _describe(root, "0.0.1")

    found = catalogue_bundle.edition_problems(published, root)

    previous = read_manifest(CATALOGUE_DIR).version
    assert f"the version went back from {previous} to 0.0.1" in found


def test_a_new_format_needs_a_new_major(tmp_path: Path) -> None:
    current = read_manifest(CATALOGUE_DIR)
    major = int(current.version.split(".")[0])
    old = tmp_path / "old.zip"
    with zipfile.ZipFile(old, "w") as archive:
        archive.writestr(
            catalogue_bundle.JSON_NAME,
            json.dumps(
                {"manifest": {"version": f"{major}.0.0", "format": current.format - 1}, "data": {}}
            ),
        )

    found = catalogue_bundle.edition_problems(old)

    assert any("without a new MAJOR" in problem for problem in found)


def test_a_dropped_key_is_named(published: Path, tmp_path: Path) -> None:
    root = _copy(tmp_path)
    path = root / "data" / "genes.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for row in data["python_regius"]:
        if row["code"] == "210_hypo":
            row["aliases"] = []
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    _set_version(root, "9.9.9")
    _describe(root, "9.9.9")

    found = catalogue_bundle.edition_problems(published, root)

    assert found == ["key dropped: gene_alias python_regius.210_hypo.hollywood"]


def test_the_command_line_refuses_and_names_the_problem(
    published: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.zip"
    broken.write_bytes(b"not a zip")

    assert catalogue_bundle.main(["--out", str(tmp_path / "a"), "--previous", str(published)]) == 0
    capsys.readouterr()
    assert catalogue_bundle.main(["--out", str(tmp_path / "b"), "--previous", str(broken)]) == 1
    assert "cannot be read" in capsys.readouterr().err


@needs_repository
def test_the_scripts_hand_the_previous_bundle_on() -> None:
    """The release job fetches the previous bundle and the build compares with it."""
    workflow = (REPOSITORY / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    build = (REPOSITORY / "scripts" / "build-catalogue-bundle.sh").read_text(encoding="utf-8")
    inside = (REPOSITORY / "scripts" / "catalogue-bundle-in-container.sh").read_text(
        encoding="utf-8"
    )

    assert "scripts/previous-catalogue-bundle.sh" in workflow
    assert '"${PREVIOUS}"' in workflow
    assert "/previous.zip:ro" in build
    assert "--previous" in inside


@needs_repository
@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_the_previous_release_is_the_highest_version_below_the_tag(tmp_path: Path) -> None:
    fake = tmp_path / "bin"
    fake.mkdir()
    gh = fake / "gh"
    gh.write_text(
        "#!/bin/bash\n"
        'if [[ "$1 $2" == "release list" ]]; then'
        " printf 'v0.0.80\\nv0.0.75\\nv0.0.74\\nnightly\\nv0.0.9\\n'; exit 0; fi\n"
        'if [[ "$1 $2" == "release download" ]]; then\n'
        '  tag="$3"; shift 3\n'
        '  while [[ $# -gt 0 ]]; do [[ "$1" == "--dir" ]] && dir="$2"; shift; done\n'
        '  [[ "$tag" == "v0.0.75" ]] && exit 1\n'
        '  touch "$dir/herpkeeper-catalogue-1.0.0.zip"; exit 0\n'
        "fi\n"
        "exit 1\n",
        encoding="utf-8",
    )
    gh.chmod(0o755)
    script = REPOSITORY / "scripts" / "previous-catalogue-bundle.sh"
    environment = {"PATH": f"{fake}:/usr/bin:/bin"}

    found = subprocess.run(  # noqa: S603 - a script of this repository
        ["bash", str(script), str(tmp_path / "out"), "v0.0.76"],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
        env=environment,
    )
    first = subprocess.run(  # noqa: S603 - a script of this repository
        ["bash", str(script), str(tmp_path / "first"), "v0.0.9"],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
        env=environment,
    )

    assert found.stdout.strip().endswith("v0.0.74/herpkeeper-catalogue-1.0.0.zip")
    assert "v0.0.75 has no catalogue bundle" in found.stderr
    assert first.stdout == ""
