# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Loading llama.cpp's family of CPU backends, and the message for a processor that lacks an instruction (an Intel
Core i7-6820HQ has AVX2 but no AVX-512: a build that needs AVX-512 stopped there with Windows error 0xC000001D)."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from istinbat.core import native_backend
from istinbat.core.models import load_llm
from istinbat.core.native_backend import EngineIncompatibleError
from istinbat.core.settings import Settings


class WindowsFault(OSError):
    """What ctypes raises on Windows for a processor fault inside a native call: an OSError with a winerror."""

    def __init__(self, winerror: int):
        super().__init__(f"[WinError {winerror}] Windows Error {winerror & 0xFFFFFFFF:#x}")
        self.winerror = winerror


class FakeGgml:
    """The few functions of ggml's backend registry that prepare() calls; remembers what it was asked."""

    def __init__(self, backends_after_load: int = 1):
        self.calls: list[tuple[str, str]] = []
        self.backends = 0
        self.backends_after_load = backends_after_load

        def count() -> int:
            return self.backends

        def load_all(path: bytes) -> None:
            self.calls.append(("load_all_from_path", Path(path.decode()).name))
            self.backends = self.backends_after_load

        def load(path: bytes) -> int:
            self.calls.append(("load", Path(path.decode()).name))
            self.backends = self.backends_after_load
            return 1

        # Plain functions: prepare() sets .argtypes / .restype on them, as it does on a ctypes function.
        self.ggml_backend_reg_count = count
        self.ggml_backend_load_all_from_path = load_all
        self.ggml_backend_load = load


@pytest.fixture(autouse=True)
def fresh_process_state(monkeypatch):
    """prepare() remembers the folder it loaded; every test starts as a new process."""
    monkeypatch.setattr(native_backend, "_prepared_folder", None)
    monkeypatch.delenv(native_backend.VARIANT_ENV, raising=False)
    monkeypatch.delenv("LLAMA_CPP_LIB_PATH", raising=False)


@pytest.fixture(params=["win32", "linux"])
def platform_name(request, monkeypatch) -> str:
    """The module only asks sys.platform which file names the backends have."""
    monkeypatch.setattr(native_backend, "sys", types.SimpleNamespace(platform=request.param))
    return request.param


def make_variants(folder: Path, platform_name: str, names=("x64", "sse42", "haswell", "skylakex")) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    pattern = "ggml-cpu-{}.dll" if platform_name == "win32" else "libggml-cpu-{}.so"
    made = [folder / pattern.format(name) for name in names]
    for path in made:
        path.write_bytes(b"x")
    # Files that are not CPU backends of the family.
    (folder / ("ggml.dll" if platform_name == "win32" else "libggml.so")).write_bytes(b"x")
    (folder / ("llama.dll" if platform_name == "win32" else "libllama.so")).write_bytes(b"x")
    return made


def test_the_windows_report_for_an_instruction_the_processor_lacks_is_recognised():
    assert native_backend.is_illegal_instruction(WindowsFault(-1073741795))   # what the log of the report shows
    assert native_backend.is_illegal_instruction(WindowsFault(0xC000001D))    # the same code, unsigned
    # Anything else is another problem and keeps its own message.
    assert not native_backend.is_illegal_instruction(WindowsFault(-1073741819))   # an access violation
    assert not native_backend.is_illegal_instruction(OSError("no such file"))
    assert not native_backend.is_illegal_instruction(ValueError("0xC000001D"))


def test_the_backends_of_the_family_are_found_by_name(tmp_path, platform_name):
    made = make_variants(tmp_path / "lib", platform_name)
    found = native_backend.cpu_variants(tmp_path / "lib")
    assert found == sorted(made)
    assert [native_backend.variant_name(path) for path in found] == ["haswell", "skylakex", "sse42", "x64"]
    assert native_backend.cpu_variants(tmp_path / "nowhere") == []


def test_a_build_without_a_family_of_cpu_backends_is_left_alone(tmp_path, platform_name):
    folder = tmp_path / "lib"
    folder.mkdir()
    # One ggml-cpu library, or a GPU build: nothing for prepare() to do.
    (folder / ("ggml-cpu.dll" if platform_name == "win32" else "libggml-cpu.so")).write_bytes(b"x")
    ggml = FakeGgml()
    assert native_backend.prepare(ggml=ggml, folder=folder, environ={}) == 0
    assert native_backend.prepare(ggml=ggml, folder=tmp_path / "nowhere", environ={}) == 0
    assert ggml.calls == []


def test_the_best_backend_is_chosen_by_llama_cpp_from_the_folder_of_the_library(tmp_path, platform_name):
    folder = tmp_path / "lib"
    make_variants(folder, platform_name)
    ggml = FakeGgml()
    assert native_backend.prepare(ggml=ggml, folder=folder, environ={}) == 4
    # llama.cpp scores every variant against the processor and registers the best; it is only told where they are.
    assert ggml.calls == [("load_all_from_path", "lib")]
    # Once per process, however many models are loaded.
    assert native_backend.prepare(ggml=ggml, folder=folder, environ={}) == 4
    assert len(ggml.calls) == 1


def test_one_backend_can_be_forced(tmp_path, platform_name):
    folder = tmp_path / "lib"
    made = make_variants(folder, platform_name)
    ggml = FakeGgml()
    native_backend.prepare(ggml=ggml, folder=folder, environ={native_backend.VARIANT_ENV: " X64 "})
    assert ggml.calls == [("load", made[0].name)] and "x64" in made[0].name


def test_forcing_a_backend_that_is_not_there_says_which_are(tmp_path, platform_name):
    folder = tmp_path / "lib"
    make_variants(folder, platform_name)
    with pytest.raises(EngineIncompatibleError) as caught:
        native_backend.prepare(ggml=FakeGgml(), folder=folder, environ={native_backend.VARIANT_ENV: "zen9"})
    assert "zen9" in str(caught.value) and "haswell, skylakex, sse42, x64" in str(caught.value)


def test_a_folder_whose_backends_cannot_be_loaded_says_so(tmp_path, platform_name):
    folder = tmp_path / "lib"
    make_variants(folder, platform_name)
    with pytest.raises(EngineIncompatibleError, match="No CPU backend of llama.cpp could be loaded"):
        native_backend.prepare(ggml=FakeGgml(backends_after_load=0), folder=folder, environ={})
    # Nothing is remembered as loaded.
    assert native_backend._prepared_folder is None


def test_a_forced_backend_that_the_processor_refuses_is_explained(tmp_path, platform_name):
    """ggml declines a backend that needs more than the processor has ("not supported on this system")."""
    folder = tmp_path / "lib"
    make_variants(folder, platform_name)
    with pytest.raises(EngineIncompatibleError) as caught:
        native_backend.prepare(
            ggml=FakeGgml(backends_after_load=0), folder=folder, environ={native_backend.VARIANT_ENV: "skylakex"}
        )
    message = str(caught.value)
    assert "'skylakex'" in message and "does not support it" in message and "haswell, sandybridge or x64" in message
    assert "damaged" not in message and native_backend._prepared_folder is None


def test_the_folder_of_the_library_is_where_llama_cpp_python_puts_it(monkeypatch, tmp_path):
    monkeypatch.setenv("LLAMA_CPP_LIB_PATH", str(tmp_path))   # llama-cpp-python's own override
    assert native_backend.library_folder() == tmp_path
    monkeypatch.delenv("LLAMA_CPP_LIB_PATH")
    package = tmp_path / "llama_cpp"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "llama_cpp", raising=False)
    assert native_backend.library_folder() == package / "lib"


def test_the_advice_depends_on_the_build(tmp_path, platform_name):
    plain = tmp_path / "plain"
    plain.mkdir()
    family = tmp_path / "family"
    make_variants(family, platform_name)
    assert "Install the latest Istinbat" in str(native_backend.incompatible_error(plain))
    forced = str(native_backend.incompatible_error(family))
    assert f"{native_backend.VARIANT_ENV}=x64" in forced and "0xC000001D" in forced


def fake_llama_cpp(monkeypatch, behaviour) -> list[dict]:
    """A llama_cpp module whose Llama(...) runs *behaviour*; returns the keyword arguments Llama was given."""
    given: list[dict] = []

    class Llama:
        def __init__(self, **kwargs):
            given.append(kwargs)
            behaviour()

    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=Llama))
    monkeypatch.setattr(native_backend, "prepare", lambda *a, **k: 0)
    return given


def settings_with_model(tmp_path: Path) -> Settings:
    model = tmp_path / "gemma-4-E2B-it-UD-Q4_K_XL.gguf"
    model.write_bytes(b"GGUF")
    settings = Settings()
    settings.paths.llm_model = str(model)
    return settings


def test_loading_a_model_that_hits_an_instruction_the_processor_lacks_says_what_to_do(monkeypatch, tmp_path):
    def fault():
        raise WindowsFault(-1073741795)

    fake_llama_cpp(monkeypatch, fault)
    with pytest.raises(EngineIncompatibleError) as caught:
        load_llm(settings_with_model(tmp_path))
    message = str(caught.value)
    assert "0xC000001D" in message and "does not have" in message and "WinError" not in message
    assert isinstance(caught.value.__cause__, WindowsFault)   # the original error stays attached for the log


def test_other_errors_of_loading_a_model_are_not_renamed(monkeypatch, tmp_path):
    def broken():
        raise OSError("model file is corrupt")

    fake_llama_cpp(monkeypatch, broken)
    with pytest.raises(OSError, match="model file is corrupt") as caught:
        load_llm(settings_with_model(tmp_path))
    assert not isinstance(caught.value, EngineIncompatibleError)


def test_the_cpu_backends_are_prepared_before_the_model_is_loaded(monkeypatch, tmp_path):
    order: list[str] = []
    given = fake_llama_cpp(monkeypatch, lambda: order.append("model"))
    monkeypatch.setattr(native_backend, "prepare", lambda *a, **k: order.append("backends") or 0)
    settings = settings_with_model(tmp_path)
    load_llm(settings)
    assert order == ["backends", "model"]
    # Loading itself is unchanged: the same arguments as before.
    llm = settings.llm
    assert given == [{
        "model_path": settings.paths.llm_model, "n_ctx": llm.context_window, "n_threads": llm.threads,
        "n_threads_batch": llm.batch_threads, "n_gpu_layers": llm.gpu_layers, "verbose": False,
    }]
