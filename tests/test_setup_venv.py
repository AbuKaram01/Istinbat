# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The script that makes the virtual environment of the packages (and the hook of the Arch ones).

It is run against a stand-in python that only records what it is asked.
"""

import os
import subprocess
from pathlib import Path

from packaging_support import PACKAGING, make_executable, needs_bash

TORCH = "pip install --quiet --no-warn-conflicts torch --index-url https://download.pytorch.org/whl/cpu"

# What the program says it depends on (the "dev" extra is for the people who work on it), for the script that
# installs the libraries one at a time.
REQUIREMENTS = [
    "numpy", "chromadb", "sentence-transformers", "rank-bm25", "markdown-it-py", "pymupdf>=1.26,<2",
    "llama-cpp-python", 'PyGObject; sys_platform != "win32"', 'pytest; extra == "dev"',
]


def fake_python(directory: Path, log: Path, version: str = "3.13") -> Path:
    """A python3 that answers the version question and 'creates' a venv whose pip only logs its calls."""
    bin_dir = directory / "bin"
    bin_dir.mkdir(exist_ok=True)
    requirements = "' '".join(REQUIREMENTS)
    make_executable(bin_dir / "python3", f"""#!/bin/sh
case "$1" in
    -c) echo {version}; exit 0 ;;
    -m) # python3 -m venv --system-site-packages DIR
        DIR="$4"
        echo "python3 -m venv $DIR" >> "{log}"
        mkdir -p "$DIR/bin"
        printf 'home = /usr/bin\\nversion = {version}.1\\n' > "$DIR/pyvenv.cfg"
        cat > "$DIR/bin/pip" <<'PIP'
#!/bin/sh
echo "CMAKE_ARGS=[$CMAKE_ARGS] pip $*" >> "{log}"
echo "$CMAKE_BUILD_PARALLEL_LEVEL" >> "{log}.parallel"
echo "$PIP_RETRIES" >> "{log}.retries"
# PyTorch's CPU build, when asked to fail.
case "$*" in *"--index-url"*) [ -z "$FAKE_TORCH_FAILS" ] || exit 1 ;; esac
# Installing the app (not updating pip itself): what pip leaves in the folder it builds in (the package's own
# folder), when asked to, and a failure, when asked to.
case "$*" in
    *"/src")
        if [ -n "$FAKE_PIP_LEAVES_BUILD" ]; then
            mkdir -p "$ISTINBAT_APP_DIR/src/build/lib" "$ISTINBAT_APP_DIR/src/src/istinbat.egg-info"
        fi
        [ -z "$FAKE_PIP_FAILS" ] || exit 1
        # Everything at once fails, installing the program alone (--no-deps) does not.
        case "$*" in *--no-deps*) ;; *) [ -z "$FAKE_PIP_FAILS_AT_ONCE" ] || exit 1 ;; esac ;;
esac
# A library that cannot be installed, when asked to.
[ -z "$FAKE_PIP_FAILS_ON" ] || case "$*" in *"$FAKE_PIP_FAILS_ON"*) exit 1 ;; esac
PIP
        chmod +x "$DIR/bin/pip"
        # What the program says it depends on, for the script that installs the libraries one at a time.
        cat > "$DIR/bin/python3" <<'PYTHON'
#!/bin/sh
printf '%s\\n' '{requirements}'
PYTHON
        chmod +x "$DIR/bin/python3" ;;
esac
""")
    return bin_dir


def run_setup_process(tmp_path, *arguments, variant=None, version="3.13", extra_env=None, check=True):
    """Run istinbat-setup-venv against the stand-in python; return the finished process, the log and the folder."""
    log = tmp_path / "calls.log"
    log.write_text("")  # Only this run's calls.
    bin_dir = fake_python(tmp_path, log, version)
    app_dir = tmp_path / "opt"
    app_dir.mkdir(exist_ok=True)
    if variant:
        (app_dir / "variant").write_text(variant + "\n")
    env = {**os.environ, "ISTINBAT_APP_DIR": str(app_dir), "ISTINBAT_PYTHON": str(bin_dir / "python3")}
    env.pop("CMAKE_ARGS", None)
    env.pop("CMAKE_BUILD_PARALLEL_LEVEL", None)
    env.pop("PIP_RETRIES", None)
    env.update(extra_env or {})
    done = subprocess.run(["sh", str(PACKAGING / "istinbat-setup-venv"), *arguments], check=check, env=env,
                          capture_output=True, text=True)
    return done, log, app_dir


def run_setup(tmp_path, *arguments, variant=None, version="3.13"):
    """Run istinbat-setup-venv against the stand-in python; return the calls it made and the application folder."""
    _done, log, app_dir = run_setup_process(tmp_path, *arguments, variant=variant, version=version)
    return log.read_text(encoding="utf-8").splitlines(), app_dir


@needs_bash
def test_the_cpu_variant_gets_cpu_pytorch_first_and_then_installs_the_app_without_cuda(tmp_path):
    calls, app_dir = run_setup(tmp_path, variant="cpu")
    assert calls[0] == f"python3 -m venv {app_dir}/venv"
    assert "install --upgrade pip" in calls[1]
    assert calls[2] == f"CMAKE_ARGS=[] {TORCH}"
    assert calls[3] == f"CMAKE_ARGS=[] pip install --quiet --no-warn-conflicts {app_dir}/src" and len(calls) == 4


@needs_bash
def test_the_cuda_variant_builds_llama_cpp_with_cuda_and_does_not_touch_pytorch(tmp_path):
    calls, app_dir = run_setup(tmp_path, variant="cuda")
    assert len(calls) == 3 and not any("torch" in call for call in calls)
    assert calls[-1] == f"CMAKE_ARGS=[-DGGML_CUDA=on] pip install --quiet --no-warn-conflicts {app_dir}/src"


@needs_bash
def test_without_a_variant_file_the_cpu_build_is_used(tmp_path):
    calls, app_dir = run_setup(tmp_path)
    assert calls[2] == f"CMAKE_ARGS=[] {TORCH}"
    assert calls[-1] == f"CMAKE_ARGS=[] pip install --quiet --no-warn-conflicts {app_dir}/src"


@needs_bash
def test_an_existing_environment_of_the_same_python_is_reused_not_recreated(tmp_path):
    run_setup(tmp_path, variant="cpu")
    calls, _ = run_setup(tmp_path, variant="cpu")
    assert not any(call.startswith("python3 -m venv") for call in calls)


@needs_bash
def test_an_environment_made_by_another_python_is_recreated(tmp_path):
    run_setup(tmp_path, variant="cpu", version="3.13")
    calls, app_dir = run_setup(tmp_path, variant="cpu", version="3.14")
    assert f"python3 -m venv {app_dir}/venv" in calls
    assert (app_dir / "venv" / "pyvenv.cfg").read_text().count("version = 3.14") == 1


@needs_bash
def test_the_python_hook_does_nothing_without_an_environment_or_when_python_did_not_change(tmp_path):
    calls, _ = run_setup(tmp_path, "--if-python-changed", variant="cpu")
    assert calls == []  # No environment yet: nothing to rebuild.

    run_setup(tmp_path, variant="cpu", version="3.13")
    calls, _ = run_setup(tmp_path, "--if-python-changed", variant="cpu", version="3.13")
    assert calls == []  # Same minor version.


@needs_bash
def test_the_python_hook_rebuilds_the_environment_after_a_new_minor_version(tmp_path):
    run_setup(tmp_path, variant="cuda", version="3.13")
    calls, app_dir = run_setup(tmp_path, "--if-python-changed", variant="cuda", version="3.14")
    assert f"python3 -m venv {app_dir}/venv" in calls
    assert calls[-1] == f"CMAKE_ARGS=[-DGGML_CUDA=on] pip install --quiet --no-warn-conflicts {app_dir}/src"


@needs_bash
def test_what_pip_leaves_in_the_package_folder_is_cleared_so_that_the_package_manager_can_remove_the_folder(tmp_path):
    _done, _log, app_dir = run_setup_process(tmp_path, extra_env={"FAKE_PIP_LEAVES_BUILD": "1"})
    assert not (app_dir / "src" / "build").exists()
    assert not list((app_dir / "src").rglob("*.egg-info"))


@needs_bash
def test_a_failed_install_clears_what_pip_left_too_and_fails_the_script(tmp_path):
    done, _log, app_dir = run_setup_process(
        tmp_path, extra_env={"FAKE_PIP_LEAVES_BUILD": "1", "FAKE_PIP_FAILS": "1"}, check=False,
    )
    assert done.returncode != 0
    assert not (app_dir / "src" / "build").exists()


@needs_bash
def test_llama_cpp_is_compiled_on_the_cores_of_the_computer_but_not_on_more_than_four(tmp_path):
    _done, log, _app_dir = run_setup_process(tmp_path)
    level = int(Path(f"{log}.parallel").read_text().split()[-1])
    assert 1 <= level <= 4


@needs_bash
def test_a_choice_of_how_many_cores_to_compile_on_is_kept(tmp_path):
    _done, log, _app_dir = run_setup_process(tmp_path, extra_env={"CMAKE_BUILD_PARALLEL_LEVEL": "7"})
    assert Path(f"{log}.parallel").read_text().split()[-1] == "7"


@needs_bash
def test_pip_tries_ten_times_unless_the_user_chose_otherwise(tmp_path):
    _done, log, _app_dir = run_setup_process(tmp_path)
    assert set(Path(f"{log}.retries").read_text().split()) == {"10"}

    chosen = tmp_path / "chosen"
    chosen.mkdir()
    _done, log, _app_dir = run_setup_process(chosen, extra_env={"PIP_RETRIES": "3"})
    assert set(Path(f"{log}.retries").read_text().split()) == {"3"}


# --- PyTorch ---

@needs_bash
def test_when_the_cpu_build_of_pytorch_cannot_be_had_the_install_goes_on_and_says_so(tmp_path):
    done, log, app_dir = run_setup_process(tmp_path, variant="cpu", extra_env={"FAKE_TORCH_FAILS": "1"})
    calls = log.read_text(encoding="utf-8").splitlines()
    assert done.returncode == 0 and "is ready" in done.stdout
    assert "could not be downloaded" in done.stdout
    assert calls[-1] == f"CMAKE_ARGS=[] pip install --quiet --no-warn-conflicts {app_dir}/src"
    # Said in words that the CI script does not take for a library that was left out.
    assert "could not set up" not in done.stdout + done.stderr


# --- When everything cannot be installed at once ---

@needs_bash
def test_when_everything_at_once_fails_the_program_and_then_each_library_are_installed_on_their_own(tmp_path):
    done, log, app_dir = run_setup_process(tmp_path, variant="cuda", extra_env={"FAKE_PIP_FAILS_AT_ONCE": "1"})
    calls = log.read_text(encoding="utf-8").splitlines()
    assert done.returncode == 0 and "is ready" in done.stdout
    all_at_once = f"pip install --quiet --no-warn-conflicts {app_dir}/src"
    program_alone = f"pip install --quiet --no-warn-conflicts --no-deps {app_dir}/src"
    assert calls[2].endswith(all_at_once)                                           # all at once, which failed
    assert calls[3].endswith(program_alone)                                         # then the program alone
    libraries = [call.split("pip install --quiet --no-warn-conflicts ", 1)[1] for call in calls[4:]]
    # The development extra is not installed on a user's computer.
    assert libraries == ["numpy", "chromadb", "sentence-transformers", "rank-bm25", "markdown-it-py",
                         "pymupdf>=1.26,<2", "llama-cpp-python", 'PyGObject; sys_platform != "win32"']


@needs_bash
def test_a_library_that_cannot_be_installed_is_named_and_the_others_are_kept(tmp_path):
    done, log, _app_dir = run_setup_process(
        tmp_path, extra_env={"FAKE_PIP_FAILS_AT_ONCE": "1", "FAKE_PIP_FAILS_ON": "chromadb"}, check=False,
    )
    calls = log.read_text(encoding="utf-8")
    assert done.returncode != 0 and "is ready" not in done.stdout
    assert "Istinbat: could not set up chromadb" in done.stderr
    assert "could not set up sentence" not in done.stderr and "could not set up llama" not in done.stderr
    assert "llama-cpp-python" in calls and "PyGObject" in calls         # the ones after it were still installed


@needs_bash
def test_when_even_the_program_cannot_be_installed_nothing_else_is_tried(tmp_path):
    done, log, _app_dir = run_setup_process(tmp_path, extra_env={"FAKE_PIP_FAILS": "1"}, check=False)
    assert done.returncode != 0 and "the program itself could not be installed" in done.stderr
    assert "chromadb" not in log.read_text(encoding="utf-8")
