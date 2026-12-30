# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The script that CI runs inside a container of each distribution to install a package and check it (and the CI job
that runs it) must agree with what the packages really install and with what the program needs."""

import re
import subprocess

import pytest
from packaging_support import PACKAGING, ROOT, needs_bash

SCRIPT = PACKAGING / "check-installed.sh"
BUILD = PACKAGING / "build.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"

# The name a pip package is imported by, where it is not the name of the package.
IMPORT_NAMES = {"markdown-it-py": "markdown_it", "rank-bm25": "rank_bm25", "llama-cpp-python": "llama_cpp",
                "sentence-transformers": "sentence_transformers"}


@needs_bash
def test_the_script_is_valid_bash():
    done = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@needs_bash
def test_the_script_refuses_to_run_without_a_package_instead_of_touching_the_machine():
    done = subprocess.run(["bash", str(SCRIPT), "deb", "/there/is/no/such.deb"], capture_output=True, text=True)
    assert done.returncode == 2
    assert "no package" in done.stderr or "There is no package" in done.stderr
    done = subprocess.run(["bash", str(SCRIPT), "zip", "x"], capture_output=True, text=True)
    assert done.returncode == 2 and "Usage" in done.stderr


def test_every_file_the_script_expects_is_one_the_packages_install():
    script = SCRIPT.read_text(encoding="utf-8")
    build = BUILD.read_text(encoding="utf-8")
    assert (ROOT / "pyproject.toml").is_file() and "/opt/istinbat/src/pyproject.toml" in script
    assert (ROOT / "src/istinbat/gui/window.py").is_file()
    assert "/opt/istinbat/src/src/istinbat/gui/window.py" in script
    assert "/usr/bin/istinbat" in script and 'cat > "$payload/usr/bin/istinbat"' in build        # put there by build.sh
    assert "/usr/lib/istinbat/setup-venv" in script and 'payload/usr/lib/istinbat/setup-venv"' in build
    assert "/opt/istinbat/variant" in script and 'payload/opt/istinbat/variant"' in build
    assert "/opt/istinbat/venv/bin/python3" in script


def test_the_script_imports_every_library_that_the_program_depends_on():
    """A dependency added to pyproject.toml has to be checked here too, or nothing looks at it."""
    tomllib = pytest.importorskip("tomllib")  # Python 3.11 and newer; the project still supports 3.10
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    script = SCRIPT.read_text(encoding="utf-8")
    for requirement in project["dependencies"]:
        name = re.match(r"[A-Za-z0-9_.-]+", requirement).group(0)
        if name == "PyGObject":
            continue                                                                   # checked as "gi" (system)
        assert f'"{name.lower()}"' in script, f"{name} is a dependency but check-installed.sh does not look at it"
        module = IMPORT_NAMES.get(name.lower(), name.replace("-", "_"))
        assert module in script, f"{name} is a dependency but {module} is not imported by check-installed.sh"
    assert "import gi" in script and "istinbat.gui.application" in script


def test_the_script_looks_at_what_the_program_shows_the_first_time_it_starts():
    script = SCRIPT.read_text(encoding="utf-8")
    assert "WelcomeDialog" in script and "open_library()" in script
    assert "read_book" in script and "book.pdf" in script and "book.docx" in script


def test_the_names_the_script_matches_are_the_ones_the_install_script_prints():
    """The script knows a library was left out from the line 'Istinbat: could not set up <library>' (and that the
    program itself was not installed from another); a change of wording in one has to be a change in the other."""
    script = SCRIPT.read_text(encoding="utf-8")
    setup = (PACKAGING / "istinbat-setup-venv").read_text(encoding="utf-8")
    assert "Istinbat: could not set up $requirement" in setup
    assert "Istinbat: could not set up" in script
    assert "Istinbat: the program itself could not be installed." in setup
    assert "the program itself could not be installed" in script
    assert "its Python environment could not be set up" in BUILD.read_text(encoding="utf-8")
    assert "environment could not be set up" in script


def test_the_workflow_runs_the_script_on_a_deb_and_on_an_rpm_distribution():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "packaging/check-installed.sh" in text
    assert set(re.findall(r"format: (deb|rpm)", text)) == {"deb", "rpm"}
    # What the project claims to support: Ubuntu's LTS, Debian's stable and the Fedora before the newest one.
    for name in ("ubuntu-24.04", "debian-13", "fedora-44"):
        assert re.search(rf"name: {re.escape(name)},[^}}]*experimental: false", text), name
    # The newest Fedora is one the libraries may not have caught up with: it may fail without failing the workflow,
    # and it alone may go without the libraries that depend on PyTorch.
    assert re.search(r"name: fedora-latest,[^}]*experimental: true", text)
    assert re.findall(r"name: (\S+),[^}]*allow_missing: '[^']+'", text) == ["fedora-latest"]
    assert 'ISTINBAT_CHECK_ALLOW_MISSING="${{ matrix.allow_missing }}"' in text
    assert "continue-on-error: ${{ matrix.experimental }}" in text


def test_the_workflow_builds_the_packages_the_way_a_developer_does_and_hands_over_the_right_one():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "bash packaging/build.sh" in text
    assert "package=$(ls packaging/dist/istinbat[_-][0-9]*.${{ matrix.format }})" in text      # Not the cuda package.
    assert "name: istinbat-linux-packages" in text
    # The runner's Microsoft package repository, which is sometimes unreachable, is taken out before apt-get update:
    # in the Linux test job as well as in the one that builds the packages.
    assert text.count('xargs -r sudo rm -f') == 2


def test_the_list_of_ci_jobs_in_the_header_and_in_the_documentation_names_the_package_job():
    header = WORKFLOW.read_text(encoding="utf-8").split("name: CI")[0]
    assert "linux-packages" in header
    assert "linux-packages" in (ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8")
