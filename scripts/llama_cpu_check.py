# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

r"""Does the llama.cpp inside a llama-cpp-python wheel run on a processor without AVX-512?

    python -I scripts\llama_cpu_check.py <wheel, or the llama_cpp\lib folder of an installation>

Why this exists. A prebuilt llama-cpp-python for Windows is compiled on whatever machine the maintainers' build ran on,
and llama.cpp then compiles for that machine's processor (GGML_NATIVE). One release is built for AVX2 and the next, on
a build machine that happens to have AVX-512, for AVX-512: the library imports fine and stops with "illegal instruction"
(Windows error 0xC000001D) the moment a model is loaded on an Intel Core i7-6820HQ or any other processor without it.
The wheel's name and version say nothing about which of the two it is.

How it tells. Every CPU backend of llama.cpp (``ggml-cpu.dll``, or one ``ggml-cpu-<level>.dll`` per instruction-set
level in a family build) exports ``ggml_cpu_has_avx512()``, ``ggml_cpu_has_avx2()`` ... which are compiled to a
constant: the function body is ``mov eax, 1; ret`` for what the library was compiled to use and ``xor eax, eax; ret``
for what not. This reads those few bytes out of the export table; nothing is loaded or run, so it works on any system
and for a DLL that this processor could not run.

The verdict:

* a single ``ggml-cpu.dll`` is portable when it was not compiled for AVX-512;
* a family of ``ggml-cpu-<level>.dll`` is portable when it has the ``x64`` baseline and every level below AVX-512 really
  was compiled without AVX-512 (llama.cpp chooses among them by what the processor has when it loads them).

The exit status is 0 when the library is portable, 1 when it is not, and 2 when there is nothing to read. Only the
Python standard library is used. Output is plain ASCII.
"""

from __future__ import annotations

import argparse
import struct
import sys
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

# Levels of the family that llama.cpp builds (ggml's CMake: GGML_CPU_ALL_VARIANTS) and what each one requires.
BASELINE = "x64"
NO_AVX512_LEVELS = frozenset({"x64", "sse42", "sandybridge", "ivybridge", "piledriver", "haswell", "alderlake"})
AVX512_LEVELS = frozenset({"skylakex", "cannonlake", "cascadelake", "icelake", "cooperlake", "zen4", "sapphirerapids"})
NEEDS_AVX2 = frozenset({"haswell", "alderlake"} | AVX512_LEVELS)
NO_AVX = frozenset({"x64", "sse42"})

_MAX_EXPORTS = 100_000   # a damaged file must not loop for ever


class PeError(ValueError):
    """The file is not a readable 64-bit Windows library."""


def _read_exports(data: bytes) -> dict[str, bytes]:
    """Return the first bytes of the code of each function a DLL exports by name."""
    try:
        if data[:2] != b"MZ":
            raise PeError("not a Windows executable")
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            raise PeError("no PE signature")
        section_count = struct.unpack_from("<H", data, pe + 6)[0]
        optional_size = struct.unpack_from("<H", data, pe + 20)[0]
        optional = pe + 24
        if struct.unpack_from("<H", data, optional)[0] != 0x20B:
            raise PeError("not a 64-bit (PE32+) file")
        export_rva, _export_size = struct.unpack_from("<II", data, optional + 112)
        if export_rva == 0:
            return {}
        sections = []
        for index in range(section_count):
            _name, virtual_size, rva, raw_size, raw_pointer = struct.unpack_from(
                "<8sIIII", data, optional + optional_size + 40 * index
            )
            sections.append((rva, max(virtual_size, raw_size), raw_pointer))

        def offset(rva: int) -> int:
            for start, size, pointer in sections:
                if start <= rva < start + size:
                    return pointer + rva - start
            raise PeError(f"address {rva:#x} is in no section")

        table = offset(export_rva)
        name_count, functions_rva, names_rva, ordinals_rva = struct.unpack_from("<IIII", data, table + 24)
        functions = offset(functions_rva)
        names = offset(names_rva)
        ordinals = offset(ordinals_rva)
        exports: dict[str, bytes] = {}
        for index in range(min(name_count, _MAX_EXPORTS)):
            name_at = offset(struct.unpack_from("<I", data, names + 4 * index)[0])
            name = data[name_at:data.index(b"\0", name_at)].decode("ascii", "replace")
            ordinal = struct.unpack_from("<H", data, ordinals + 2 * index)[0]
            code_at = offset(struct.unpack_from("<I", data, functions + 4 * ordinal)[0])
            exports[name] = data[code_at:code_at + 8]
        return exports
    except (struct.error, ValueError, IndexError) as error:
        raise PeError(str(error)) from error


def _constant(code: bytes) -> int | None:
    """Return the value that a function returns when its whole body is "return <constant>", else None."""
    if code[:1] == b"\xB8" and code[5:6] == b"\xC3":              # mov eax, imm32 ; ret
        return struct.unpack_from("<I", code, 1)[0]
    if code[:3] in (b"\x33\xC0\xC3", b"\x31\xC0\xC3"):             # xor eax, eax ; ret
        return 0
    return None


def cpu_features(data: bytes) -> dict[str, int | None]:
    """Return what a CPU backend DLL was compiled for: {"avx2": 1, "avx512": 0, ...}; None for a body not understood."""
    prefix = "ggml_cpu_has_"
    exports = _read_exports(data)
    return {name[len(prefix):]: _constant(code) for name, code in exports.items() if name.startswith(prefix)}


@dataclass
class Verdict:
    """What the check found: whether the library is portable, and the lines that say why."""

    portable: bool = True
    lines: list[str] = field(default_factory=list)

    def fail(self, line: str) -> None:
        """Record a reason why the library is not portable."""
        self.portable = False
        self.lines.append("  - " + line)

    def note(self, line: str) -> None:
        """Record something that is true of the library but does not change the verdict."""
        self.lines.append("  . " + line)


def check(libraries: Mapping[str, bytes]) -> Verdict:
    """Judge CPU backend DLLs (file name -> content) as described in the module's text."""
    verdict = Verdict()
    names = {name.lower(): data for name, data in libraries.items()}
    family = {n[len("ggml-cpu-"):-len(".dll")]: d for n, d in names.items() if n.startswith("ggml-cpu-")}
    single = names.get("ggml-cpu.dll")
    if not family and single is None:
        verdict.fail("there is no ggml-cpu*.dll: the library has no CPU backend at all")
        return verdict

    def features(label: str, data: bytes) -> dict[str, int | None] | None:
        try:
            found = cpu_features(data)
        except PeError as error:
            verdict.fail(f"{label} cannot be read ({error})")
            return None
        if "avx512" not in found or found["avx512"] is None:
            verdict.fail(f"{label} does not say whether it needs AVX-512 (its ggml_cpu_has_avx512 was not understood)")
            return None
        return found

    if single is not None:
        found = features("ggml-cpu.dll", single)
        if found is not None:
            if found["avx512"]:
                verdict.fail("ggml-cpu.dll is compiled for AVX-512: it stops with 'illegal instruction' (0xC000001D) "
                             "on a processor without it, such as an Intel Skylake laptop")
            else:
                needs = "needs AVX2" if found.get("avx2") else "does not need AVX2"
                verdict.note(f"ggml-cpu.dll is not compiled for AVX-512; it is a single build and {needs}")
    if family:
        if BASELINE not in family:
            verdict.fail(f"the family has no ggml-cpu-{BASELINE}.dll, the baseline that runs on every x86-64 processor")
        for level, data in sorted(family.items()):
            found = features(f"ggml-cpu-{level}.dll", data)
            if found is None:
                continue
            if level in NO_AVX512_LEVELS and found["avx512"]:
                verdict.fail(f"ggml-cpu-{level}.dll was compiled for AVX-512, which its level must not need")
            if level in AVX512_LEVELS and not found["avx512"]:
                verdict.fail(f"ggml-cpu-{level}.dll was not compiled for AVX-512, so it is not what its name says")
            if level in NEEDS_AVX2 and not found.get("avx2"):
                verdict.fail(f"ggml-cpu-{level}.dll was not compiled for AVX2, so it is not what its name says")
            if level in NO_AVX and found.get("avx"):
                verdict.fail(f"ggml-cpu-{level}.dll was compiled for AVX, which its level must not need")
        verdict.note(f"family of {len(family)} CPU backends: {', '.join(sorted(family))}")
    return verdict


def read_libraries(source: Path) -> dict[str, bytes]:
    """Return the CPU backend DLLs (``ggml-cpu*.dll``) of a wheel or of a folder, by file name."""
    found: dict[str, bytes] = {}
    if source.is_dir():
        for path in sorted(source.rglob("ggml-cpu*.dll")):
            found.setdefault(path.name, path.read_bytes())
    else:
        with zipfile.ZipFile(source) as wheel:
            for entry in wheel.namelist():
                name = entry.rsplit("/", 1)[-1]
                if name.lower().startswith("ggml-cpu") and name.lower().endswith(".dll"):
                    found.setdefault(name, wheel.read(entry))
    return found


def main(argv: list[str] | None = None) -> int:
    """Check the wheel or folder named on the command line; return 0 portable, 1 not portable, 2 nothing to read."""
    parser = argparse.ArgumentParser(description="Does the llama.cpp in a llama-cpp-python wheel run without AVX-512?")
    parser.add_argument("source", type=Path, help="a .whl file, or a llama_cpp\\lib folder")
    arguments = parser.parse_args(argv)
    try:
        libraries = read_libraries(arguments.source)
    except (OSError, zipfile.BadZipFile) as error:
        print(f"Cannot read {arguments.source}: {error}")
        return 2
    verdict = check(libraries)
    print(f"{arguments.source.name}: " + ("portable (runs without AVX-512)" if verdict.portable else "NOT portable"))
    for line in verdict.lines:
        print(line)
    return 0 if verdict.portable else 1


if __name__ == "__main__":
    sys.exit(main())
