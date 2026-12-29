# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Loading llama.cpp's CPU backend on any x86-64 processor.

llama.cpp's matrix kernels are compiled for one set of CPU instructions. A build made for AVX-512 runs on a processor
that has it and stops with "illegal instruction" (Windows error 0xC000001D) on one that does not: Intel Skylake
laptops such as the Core i7-6820HQ, most AMD processors before Zen 4, and so on. So the llama-cpp-python that Istinbat
ships is built as a family of CPU backends, one library per instruction-set level (``ggml-cpu-x64``, ``-sse42``,
``-sandybridge``, ``-haswell`` (AVX2), ``-skylakex`` and ``-icelake`` (AVX-512), ``-alderlake`` ...), and llama.cpp
picks the best one that the processor supports when it is asked to load them. The Python wrapper never asks, and
llama.cpp's own fallback looks only beside python.exe, so :func:`prepare` asks, with the folder of the library, before
the first model is loaded.

A build without such a family (one ``ggml-cpu`` library, or a GPU build) is left alone.

``ISTINBAT_CPU_VARIANT=x64`` (or ``sse42``, ``haswell`` ...) loads exactly that backend instead of the best one: a way
out on a machine where the automatic choice turns out wrong, and a way to compare speeds.
"""

from __future__ import annotations

import ctypes
import importlib
import importlib.util
import logging
import os
import platform
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)


class EngineIncompatibleError(RuntimeError):
    """The language model's engine (llama.cpp) cannot run on this processor."""

VARIANT_ENV = "ISTINBAT_CPU_VARIANT"

# STATUS_ILLEGAL_INSTRUCTION: what Windows reports for an instruction that the processor does not have.
ILLEGAL_INSTRUCTION = 0xC000001D

# The library folder whose CPU backends were loaded in this process (they are loaded once).
_prepared_folder: Path | None = None


def library_folder() -> Path | None:
    """Return the folder of llama.cpp's libraries, without importing llama_cpp (which loads them)."""
    override = os.environ.get("LLAMA_CPP_LIB_PATH")   # the same override that llama-cpp-python honours
    if override:
        return Path(override)
    try:
        spec = importlib.util.find_spec("llama_cpp")
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.origin:
        return None
    return Path(spec.origin).parent / "lib"


def cpu_variants(folder: Path) -> list[Path]:
    """Return the CPU backend libraries (``ggml-cpu-<name>``) in *folder*, sorted by name."""
    if not folder.is_dir():
        return []
    pattern = "ggml-cpu-*.dll" if sys.platform == "win32" else "libggml-cpu-*.so"
    return sorted(folder.glob(pattern))


def variant_name(path: Path) -> str:
    """Return ``haswell`` for ``ggml-cpu-haswell.dll`` (or ``libggml-cpu-haswell.so``)."""
    return path.stem.removeprefix("lib").removeprefix("ggml-cpu-")


def describe_processor() -> str:
    """Return a short description of this processor for messages."""
    return platform.processor() or platform.machine() or "unknown"


def _ggml_library(folder: Path) -> Any:
    """Return the loaded ggml library (llama.cpp's backend registry) as a ctypes handle."""
    try:
        return importlib.import_module("llama_cpp._ggml").libggml
    except (ImportError, AttributeError):   # an older llama-cpp-python has no such module
        name = "ggml.dll" if sys.platform == "win32" else "libggml.so"
        return ctypes.CDLL(str(folder / name))


def prepare(ggml: Any = None, folder: Path | None = None, environ: Mapping[str, str] | None = None) -> int:
    """Make llama.cpp load its CPU backends (the best one for this processor); return how many variants there are.

    Does nothing (and returns 0) for a build that has no family of CPU backends. Call it after ``import llama_cpp`` and
    before the first model is loaded; it loads them once per process. *ggml*, *folder* and *environ* are for tests.

    Raises:
        EngineIncompatibleError: ``ISTINBAT_CPU_VARIANT`` names a backend that is not there, or no CPU backend could be
            loaded from the folder.
    """
    global _prepared_folder
    folder = folder if folder is not None else library_folder()
    if folder is None:
        return 0
    variants = cpu_variants(folder)
    if not variants:
        return 0
    if _prepared_folder == folder:
        return len(variants)
    environ = os.environ if environ is None else environ

    ggml = ggml if ggml is not None else _ggml_library(folder)
    ggml.ggml_backend_reg_count.restype = ctypes.c_size_t
    ggml.ggml_backend_load_all_from_path.argtypes = [ctypes.c_char_p]
    ggml.ggml_backend_load_all_from_path.restype = None
    ggml.ggml_backend_load.argtypes = [ctypes.c_char_p]
    ggml.ggml_backend_load.restype = ctypes.c_void_p

    wanted = environ.get(VARIANT_ENV, "").strip().lower()
    if wanted:
        chosen = next((path for path in variants if variant_name(path) == wanted), None)
        if chosen is None:
            available = ", ".join(variant_name(path) for path in variants)
            raise EngineIncompatibleError(
                f"{VARIANT_ENV}={wanted} names a CPU backend that is not installed. Available: {available}."
            )
        ggml.ggml_backend_load(os.fsencode(chosen))
    else:
        ggml.ggml_backend_load_all_from_path(os.fsencode(folder))

    if ggml.ggml_backend_reg_count() == 0 and wanted:
        # ggml checks the processor itself and refuses a backend that needs more than it has, instead of crashing.
        raise EngineIncompatibleError(
            f"The CPU backend '{wanted}' ({VARIANT_ENV}) was refused: this processor does not support it, or it could "
            f"not be loaded from {folder}. Remove {VARIANT_ENV} to let llama.cpp pick the best one, or name an older "
            "one (haswell, sandybridge or x64)."
        )
    if ggml.ggml_backend_reg_count() == 0:
        raise EngineIncompatibleError(
            f"No CPU backend of llama.cpp could be loaded from {folder} ({len(variants)} found). The installation is "
            "damaged or a library it needs is missing: reinstall Istinbat."
        )
    LOGGER.info("llama.cpp CPU backends: %d variants in %s%s", len(variants), folder,
                f", forced to {wanted}" if wanted else "")
    _prepared_folder = folder
    return len(variants)


def is_illegal_instruction(error: BaseException) -> bool:
    """Return whether *error* is Windows' report of an instruction that this processor does not have.

    On Windows, ctypes turns the processor's fault inside a native call into ``OSError: [WinError -1073741795]``.
    """
    code = getattr(error, "winerror", None)
    return isinstance(code, int) and (code & 0xFFFFFFFF) == ILLEGAL_INSTRUCTION


def incompatible_error(folder: Path | None = None) -> EngineIncompatibleError:
    """Make the error that a job raises when llama.cpp stopped on an instruction this processor does not have."""
    folder = folder if folder is not None else library_folder()
    has_family = bool(folder and cpu_variants(folder))
    advice = (
        f"Set {VARIANT_ENV}=x64 and try again: that backend runs on every x86-64 processor, only slower."
        if has_family else
        "Install the latest Istinbat, which carries a build of llama.cpp that adapts to the processor."
    )
    return EngineIncompatibleError(
        "The language model's engine (llama.cpp) stopped on a CPU instruction that this processor "
        f"({describe_processor()}) does not have: Windows error 0xC000001D, illegal instruction. {advice}"
    )
