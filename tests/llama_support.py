# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Stand-ins for the CPU backend libraries of llama.cpp (``ggml-cpu*.dll``), shared by the tests of
scripts/llama_cpu_check.py and of the wheelhouse that is built with it.

A library here is a real (tiny) 64-bit Windows file: a PE with the export table that the check reads, in which the
``ggml_cpu_has_*`` functions return constants, as the compiler makes them in llama.cpp's own libraries.
"""

from __future__ import annotations

import struct

RETURN_ONE = b"\xB8\x01\x00\x00\x00\xC3"      # mov eax, 1 ; ret   (what MSVC makes of "return 1")
RETURN_ZERO = b"\x33\xC0\xC3"                  # xor eax, eax ; ret  (what it makes of "return 0")


def make_dll(avx: int = 1, avx2: int = 1, avx512: int = 0, body: bytes | None = None) -> bytes:
    """A 64-bit Windows library whose ggml_cpu_has_* functions return the given constants.

    *body* replaces the code of ggml_cpu_has_avx512 (to give it a body that is not a constant).
    """
    functions = {
        "ggml_cpu_has_avx": RETURN_ONE if avx else RETURN_ZERO,
        "ggml_cpu_has_avx2": RETURN_ONE if avx2 else RETURN_ZERO,
        "ggml_cpu_has_avx512": body or (RETURN_ONE if avx512 else RETURN_ZERO),
        "ggml_cpu_init": b"\xC3",                  # something else, which the check must not care about
    }
    names = sorted(functions)                     # a real export table is sorted by name
    section_rva, section_raw = 0x1000, 0x200

    export_size = 40
    functions_at = export_size
    names_at = functions_at + 4 * len(names)
    ordinals_at = names_at + 4 * len(names)
    strings_at = ordinals_at + 2 * len(names)
    name_offsets, cursor = {}, strings_at
    for name in names:
        name_offsets[name] = cursor
        cursor += len(name) + 1
    code_offsets = {}
    cursor = (cursor + 15) & ~15
    for name in names:
        code_offsets[name] = cursor
        cursor += len(functions[name]) + 1

    section = bytearray(cursor + 16)
    struct.pack_into("<IIHHIIIIIII", section, 0, 0, 0, 0, 0, 0, 1, len(names), len(names),
                     section_rva + functions_at, section_rva + names_at, section_rva + ordinals_at)
    for index, name in enumerate(names):
        struct.pack_into("<I", section, functions_at + 4 * index, section_rva + code_offsets[name])
        struct.pack_into("<I", section, names_at + 4 * index, section_rva + name_offsets[name])
        struct.pack_into("<H", section, ordinals_at + 2 * index, index)
        section[name_offsets[name]:name_offsets[name] + len(name)] = name.encode("ascii")
        section[code_offsets[name]:code_offsets[name] + len(functions[name])] = functions[name]

    optional_size = 240
    pe = 0x80
    header = bytearray(section_raw)
    header[0:2] = b"MZ"
    struct.pack_into("<I", header, 0x3C, pe)
    header[pe:pe + 4] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", header, pe + 4, 0x8664, 1, 0, 0, 0, optional_size, 0x2022)
    optional = pe + 24
    struct.pack_into("<H", header, optional, 0x20B)
    struct.pack_into("<II", header, optional + 112, section_rva, export_size)
    struct.pack_into("<8sIIIIIIHHI", header, optional + optional_size, b".text", len(section), section_rva,
                     len(section), section_raw, 0, 0, 0, 0, 0x60000020)
    return bytes(header) + bytes(section)


# What a family build has: a baseline and a level for each instruction-set generation, as ggml's CMake names them.
def family(**overrides: bytes) -> dict[str, bytes]:
    libraries = {
        "ggml-cpu-x64.dll": make_dll(avx=0, avx2=0),
        "ggml-cpu-sse42.dll": make_dll(avx=0, avx2=0),
        "ggml-cpu-sandybridge.dll": make_dll(avx=1, avx2=0),
        "ggml-cpu-haswell.dll": make_dll(avx=1, avx2=1),
        "ggml-cpu-skylakex.dll": make_dll(avx=1, avx2=1, avx512=1),
        "ggml-cpu-icelake.dll": make_dll(avx=1, avx2=1, avx512=1),
        "ggml-cpu-alderlake.dll": make_dll(avx=1, avx2=1),
    }
    libraries.update({name.replace("_", "-"): data for name, data in overrides.items()})
    return libraries
