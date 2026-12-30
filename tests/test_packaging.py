# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Checks on the Linux packaging files: the PKGBUILD, the hook, what build.sh puts in the .deb and the .rpm, the
desktop entry, and that the shell scripts parse and read the version from the package."""

import re
import subprocess

import pytest
from packaging_support import APP_ID, ARCH, PACKAGING, ROOT, needs_bash

import istinbat

SCRIPTS = [
    PACKAGING / "build.sh",
    PACKAGING / "build-arch.sh",
    PACKAGING / "istinbat-setup-venv",
    PACKAGING / "check-installed.sh",
    ROOT / "scripts" / "install-debian.sh",
    ROOT / "scripts" / "install-arch.sh",
]
BUILD = PACKAGING / "build.sh"
LIBADWAITA = ".".join(map(str, istinbat.MIN_LIBADWAITA))


def pkgbuild_value(name):
    match = re.search(rf"^{name}=(.+)$", (ARCH / "PKGBUILD").read_text(encoding="utf-8"), re.MULTILINE)
    return match.group(1).strip("'\"") if match else None


def test_the_pkgbuild_version_matches_the_package_version():
    assert pkgbuild_value("pkgver") == istinbat.__version__


def test_the_pkgbuild_builds_a_cpu_and_a_cuda_package_that_conflict():
    text = (ARCH / "PKGBUILD").read_text(encoding="utf-8")
    assert "pkgname=('istinbat' 'istinbat-cuda')" in text
    assert "conflicts=('istinbat-cuda')" in text and "conflicts=('istinbat')" in text
    assert "'python-pytorch'" in text and "'python-pytorch-cuda' 'cuda'" in text


def test_the_pkgbuild_installs_what_the_shared_setup_script_needs():
    """The variant file, the script itself and the hook that rebuilds the environment after a Python upgrade."""
    text = (ARCH / "PKGBUILD").read_text(encoding="utf-8")
    assert "> \"$pkgdir/opt/istinbat/variant\"" in text
    assert "_install_payload cpu" in text and "_install_payload cuda" in text
    assert '"$source_dir/packaging/istinbat-setup-venv" "$pkgdir/usr/lib/istinbat/setup-venv"' in text
    assert "/usr/share/libalpm/hooks/istinbat-python.hook" in text
    assert text.count("install=istinbat.install") == 2          # One install script, for both variants.


def test_the_install_script_never_aborts_the_transaction_and_points_at_the_welcome_guide():
    content = (ARCH / "istinbat.install").read_text(encoding="utf-8")
    assert "post_install()" in content and "post_upgrade()" in content and "post_remove()" in content
    assert "if ! /usr/lib/istinbat/setup-venv" in content
    assert "Welcome Guide" in content
    assert "rm -rf /opt/istinbat\n" in content


def test_the_hook_rebuilds_the_environment_after_a_python_upgrade():
    hook = (ARCH / "istinbat.hook").read_text(encoding="utf-8")
    assert "Target = python" in hook and "Exec = /usr/lib/istinbat/setup-venv --if-python-changed" in hook


@needs_bash
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda path: path.name)
def test_every_shell_script_parses(script):
    assert script.exists()
    subprocess.run(["bash", "-n", str(script)], check=True)


@needs_bash
def test_the_pkgbuild_parses_and_defines_both_package_functions():
    result = subprocess.run(
        ["bash", "-c", f'source "{ARCH / "PKGBUILD"}"; declare -F package_istinbat package_istinbat-cuda check'],
        capture_output=True, text=True, check=True,
    )
    assert result.stdout.split() == ["package_istinbat", "package_istinbat-cuda", "check"]


# -- What build.sh puts into the .deb and the .rpm ----------------------------------

def test_the_deb_and_rpm_run_the_shared_setup_script_and_keep_the_install_when_it_fails():
    text = BUILD.read_text(encoding="utf-8")
    assert "if ! /usr/lib/istinbat/setup-venv; then" in text
    assert 'cp "$PROJECT_ROOT/packaging/istinbat-setup-venv" "$payload/usr/lib/istinbat/setup-venv"' in text
    assert '"$variant" > "$payload/opt/istinbat/variant"' in text
    assert text.count('echo "    sudo /usr/lib/istinbat/setup-venv"') == 1     # What the warning tells the user to run.
    # The maintainer script of the deb ends with exit 0 whatever the setup did: the files are in place.
    assert "set -e\\n%s\\nexit 0" in text


def test_removing_a_deb_or_rpm_removes_the_whole_folder_the_install_made():
    text = BUILD.read_text(encoding="utf-8")
    assert text.count("rm -rf /opt/istinbat\n") == 2               # postrm and %postun
    assert "rm -rf /opt/istinbat/venv" not in text
    assert "/usr/lib/istinbat\n" in text                           # Owned by the rpm, so it goes with it.


def test_the_deb_and_rpm_ask_for_the_libadwaita_that_the_interface_needs():
    text = BUILD.read_text(encoding="utf-8")
    assert f"gir1.2-adw-1 (>= {LIBADWAITA})" in text
    assert f"libadwaita >= {LIBADWAITA}" in text


def test_the_deb_and_rpm_payload_carries_the_license_files_pyproject_names():
    """pip builds the app from /opt/istinbat/src; a license file that pyproject.toml names but the payload lacks
    makes setuptools warn on every install (and it is due to become an error)."""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    names = re.findall(r'"([^"]+)"', re.search(r"license-files\s*=\s*\[(.*?)\]", pyproject, re.DOTALL).group(1))
    assert names
    text = BUILD.read_text(encoding="utf-8")
    copy = text[text.index('mkdir -p "$payload/opt/istinbat/src"'):text.index("find \"$payload/opt/istinbat/src\"")]
    for name in names:
        assert f'"$PROJECT_ROOT/{name}"' in copy, name


def test_the_build_scripts_read_the_version_from_the_package_and_do_not_delete_each_others_packages():
    """build.sh and build-arch.sh share packaging/dist; neither may wipe the whole folder."""
    for script in ("build.sh", "build-arch.sh"):
        text = (PACKAGING / script).read_text(encoding="utf-8")
        assert "src/istinbat/__init__.py" in text, script
        assert 'rm -rf "$OUT_DIR"' not in text and 'rm -rf "$WORK_DIR" "$OUT_DIR"' not in text, script


def test_the_app_icon_is_a_single_svg():
    icons = [path for path in (ROOT / "data" / "icons").rglob("*") if path.is_file()]
    assert [path.name for path in icons] == [f"{APP_ID}.svg"]
    assert icons[0].parent.name == "apps" and icons[0].parent.parent.name == "scalable"


def test_the_desktop_entry_points_at_the_installed_launcher_and_icon():
    entry = (ROOT / "data" / f"{APP_ID}.desktop").read_text(encoding="utf-8")
    assert "Exec=istinbat" in entry and f"Icon={APP_ID}" in entry and "Name[ar]=" in entry


def test_the_license_file_and_spdx_headers_are_present():
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in (ROOT / "LICENSE").read_text(encoding="utf-8")
    for module in (ROOT / "src" / "istinbat").rglob("*.py"):
        assert "SPDX-License-Identifier: AGPL-3.0-or-later" in module.read_text(encoding="utf-8"), module
