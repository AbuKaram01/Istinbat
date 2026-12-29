# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""scripts/llama_cpu_check.py: does the llama.cpp in a wheel run on a processor without AVX-512?

The Windows library in a llama-cpp-python wheel was once built for AVX-512 and stopped with "illegal instruction"
(0xC000001D) on an Intel Core i7-6820HQ. The check reads the export table of each ``ggml-cpu*.dll``; these tests give it
small Windows libraries that they make themselves (a PE file with the few exports it looks at), so nothing here needs a
real wheel or a Windows machine.
"""

from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest
from llama_support import family, make_dll
from packaging_support import ROOT

_spec = importlib.util.spec_from_file_location("llama_cpu_check", ROOT / "scripts" / "llama_cpu_check.py")
llama_cpu_check = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = llama_cpu_check   # a dataclass looks its module up
_spec.loader.exec_module(llama_cpu_check)


def folder_of(tmp_path: Path, libraries: dict[str, bytes]) -> Path:
    folder = tmp_path / "lib"
    folder.mkdir()
    for name, data in libraries.items():
        (folder / name).write_bytes(data)
    return folder


def test_what_a_library_was_compiled_for_is_read_from_its_exports_without_running_it():
    assert llama_cpu_check.cpu_features(make_dll(avx=1, avx2=1, avx512=1)) == {"avx": 1, "avx2": 1, "avx512": 1}
    assert llama_cpu_check.cpu_features(make_dll(avx=0, avx2=0, avx512=0)) == {"avx": 0, "avx2": 0, "avx512": 0}
    # A body that is not "return <constant>" is reported as not understood, not guessed.
    assert llama_cpu_check.cpu_features(make_dll(body=b"\x55\x48\x89\xE5\xC3"))["avx512"] is None


@pytest.mark.parametrize("data", [b"", b"MZ", b"not a library at all", b"MZ" + bytes(100)])
def test_a_file_that_is_not_a_library_is_an_error_not_a_crash(data):
    with pytest.raises(llama_cpu_check.PeError):
        llama_cpu_check.cpu_features(data)


def test_a_single_cpu_backend_for_avx2_is_portable_and_one_for_avx512_is_not():
    """The 0.3.36 wheel had the first and the 0.3.38 wheel the second: same name, same file names."""
    portable = llama_cpu_check.check({"ggml-cpu.dll": make_dll(avx512=0)})
    assert portable.portable, portable.lines
    broken = llama_cpu_check.check({"ggml-cpu.dll": make_dll(avx512=1)})
    assert not broken.portable
    assert "AVX-512" in broken.lines[0] and "0xC000001D" in broken.lines[0]


def test_a_complete_family_is_portable():
    verdict = llama_cpu_check.check(family())
    assert verdict.portable, verdict.lines
    assert "family of 7 CPU backends" in verdict.lines[-1]


def test_a_family_needs_its_baseline():
    libraries = family()
    del libraries["ggml-cpu-x64.dll"]
    verdict = llama_cpu_check.check(libraries)
    assert not verdict.portable and "baseline" in verdict.lines[0]


@pytest.mark.parametrize(
    "level, data, complaint",
    [
        ("haswell", make_dll(avx=1, avx2=1, avx512=1), "compiled for AVX-512, which its level must not need"),
        ("skylakex", make_dll(avx=1, avx2=1, avx512=0), "not compiled for AVX-512"),
        ("haswell", make_dll(avx=1, avx2=0), "not compiled for AVX2"),
        ("sse42", make_dll(avx=1, avx2=0), "compiled for AVX, which its level must not need"),
    ],
)
def test_a_level_that_is_not_what_its_name_says_is_refused(level, data, complaint):
    verdict = llama_cpu_check.check(family(**{f"ggml_cpu_{level}.dll": data}))
    assert not verdict.portable
    assert any(complaint in line and level in line for line in verdict.lines), verdict.lines


def test_a_library_that_cannot_be_read_or_understood_is_not_portable():
    unreadable = llama_cpu_check.check({"ggml-cpu.dll": b"MZ garbage"})
    assert not unreadable.portable and "cannot be read" in unreadable.lines[0]
    unclear = llama_cpu_check.check({"ggml-cpu.dll": make_dll(body=b"\x55\xC3")})
    assert not unclear.portable and "does not say whether it needs AVX-512" in unclear.lines[0]


def test_no_cpu_backend_at_all_is_not_portable():
    verdict = llama_cpu_check.check({})
    assert not verdict.portable and "no CPU backend" in verdict.lines[0]


def test_a_folder_is_read_by_the_file_names_of_the_backends_only(tmp_path):
    folder = folder_of(tmp_path, {**family(), "llama.dll": b"x", "ggml.dll": b"x", "ggml-base.dll": b"x"})
    libraries = llama_cpu_check.read_libraries(folder)
    assert sorted(libraries) == sorted(family())


def test_a_wheel_is_read_without_unpacking_it(tmp_path):
    wheel = tmp_path / "llama_cpp_python-1.0-py3-none-win_amd64.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("llama_cpp/lib/ggml-cpu.dll", make_dll(avx512=1))
        archive.writestr("llama_cpp/lib/llama.dll", b"x")
        archive.writestr("llama_cpp/__init__.py", "")
    assert sorted(llama_cpu_check.read_libraries(wheel)) == ["ggml-cpu.dll"]


def test_the_exit_status_says_portable_not_portable_or_nothing_to_read(tmp_path, capsys):
    good = folder_of(tmp_path, family())
    assert llama_cpu_check.main([str(good)]) == 0
    assert "portable (runs without AVX-512)" in capsys.readouterr().out

    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "ggml-cpu.dll").write_bytes(make_dll(avx512=1))
    assert llama_cpu_check.main([str(bad)]) == 1
    assert "NOT portable" in capsys.readouterr().out

    assert llama_cpu_check.main([str(tmp_path / "nowhere.whl")]) == 2
    assert "Cannot read" in capsys.readouterr().out


def test_the_check_needs_nothing_but_the_standard_library():
    text = (ROOT / "scripts" / "llama_cpu_check.py").read_text(encoding="utf-8")
    imported = {line.split()[1].split(".")[0] for line in text.splitlines() if line.startswith(("import ", "from "))}
    allowed = {"__future__", "argparse", "collections", "struct", "sys", "zipfile", "dataclasses", "pathlib", "typing"}
    assert imported <= allowed, imported
