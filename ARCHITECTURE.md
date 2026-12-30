# Architecture

Istinbat is a GTK 4 desktop application over a retrieval-augmented
question-answering engine. The engine knows nothing about the interface
or its language; the interface starts jobs, shows progress and renders
answers.

## Layers

```mermaid
flowchart TD
    GUI["gui/ — GTK 4 + libadwaita"] --> SVC["services/ — worker, downloads, shared state"]
    GUI --> CORE["core/ — engine, indexing, retrieval, safety"]
    SVC --> CORE
    SVC --> STO["storage/ — conversations (SQLite)"]
    GUI --> STO
    STO --> CORE
```

`core/` imports nothing from the other layers and no GTK. It never
produces display text: it reports progress and status as stable keys, and
the interface translates them (`i18n/`, English fallback). `storage/` is
separate on purpose; the engine does not depend on it.

## Layout

```
src/istinbat/
├── core/          Engine, indexing, retrieval, prompts, safety, downloads
├── storage/       Conversations in SQLite
├── services/      Serial worker, download service, shared application state
├── gui/           Application, window, chat, library, preferences, welcome guide
├── i18n/          English and Arabic catalogs, runtime switching
├── markdown.py    Markdown to a toolkit-independent document model
└── winsupport.py  Windows start-up: GTK runtime, console-less launch, toasts
```

| Module (`core/`) | Responsibility |
|------------------|----------------|
| `engine.py` | `Engine`: `load`, `index_library`, `rebuild_index`, `remove_book`, `ask` |
| `indexer.py`, `manifest.py` | Incremental indexing; which files are indexed and with which chunking |
| `books.py`, `readers.py` | Book discovery; text from `.txt`, PDF and `.docx` files, why a file gave none, and the cache of that text |
| `chunking.py`, `sentences.py` | Sentence-aligned overlapping chunks |
| `arabic.py`, `tokenizer.py`, `language.py` | Arabic normalization and light stemming, keyword tokens, language detection |
| `retrieval.py` | `Retriever`: vector search, BM25, rank fusion, reranking |
| `rewriting.py`, `history.py` | Follow-up rewriting; in-memory turns for it |
| `prompts.py`, `safety.py` | Prompts in Arabic and English; prompt-injection defenses |
| `generation.py` | Answer generation with streaming and cancellation |
| `models.py` | Opens ChromaDB and loads the models; heavy imports deferred |
| `native_backend.py` | Loads llama.cpp's CPU backend that suits the processor (see below) |
| `catalog.py`, `downloads.py` | Fixed model catalog; resumable downloader |
| `settings.py`, `paths.py`, `progress.py` | Typed settings, per-user paths, progress types |

## Answering a question

```
question
 → rewrite a follow-up into a standalone question   (when needed)
 → vector search     bge-m3 embedding · ChromaDB
 → keyword search    BM25 over normalized text
 → reciprocal rank fusion
 → rerank            bge-reranker-v2-m3
 → build context     within the character budget
 → generate          Gemma through llama.cpp, streamed
 → check the answer  withhold or clean it before it is shown or stored
```

Defaults: 15 candidates from each search, 6 fused candidates reranked, 3
sources kept. A conversation can restrict the search to chosen books.

## Indexing a library

```
scan the books folder   each book is new, modified or indexed
 → drop the vectors of deleted and changed books
 → split into chunks     sentence-aligned, ≤ 1200 characters, 2-sentence overlap
 → embed in batches → upsert into ChromaDB
 → commit the book to the manifest
refresh the BM25 index once the run ends
```

Each book is committed as soon as it is done, so stopping or crashing
never loses finished work.

## Design decisions

* **Engine without UI.** `Engine.ask` runs on a background thread and
  reports through callbacks; Stop is a cancel callable polled at safe
  points.
* **One serial worker.** The engine is not thread-safe, so every blocking
  job runs on one thread, one at a time. A search can never overlap an
  indexing run. Results return to the GTK main thread through `dispatch`.
* **Deferred heavy imports.** PyTorch, llama.cpp and ChromaDB load on
  first use. The window opens instantly and tests run without them.
* **One llama.cpp for every x86-64 processor.** llama.cpp compiles its
  matrix kernels for one set of CPU instructions. A build for AVX-512 stops
  with "illegal instruction" (Windows error `0xC000001D`) on a processor
  without it, such as an Intel Core i7-6820HQ, and the maintainers' prebuilt
  Windows wheel is built for whatever their build machine has: one release
  was AVX2, the next AVX-512. The Windows installer therefore compiles
  llama.cpp as a family of backends (`ggml-cpu-x64.dll`, `-haswell`,
  `-skylakex` ...) and `core/native_backend.py` makes llama.cpp load the
  best one for the processor before the model is loaded. AVX2 and
  AVX-512 processors keep their fast kernels. `ISTINBAT_CPU_VARIANT=<name>`
  forces one backend. If the library still hits an unsupported instruction,
  the error says so instead of showing a raw Windows code.
* **Hybrid retrieval.** Meaning search finds paraphrases; keyword search
  finds exact names and terms; fusion plus reranking picks the best few.
* **Prompt language follows answer language.** The most reliable way to
  get an Arabic answer from English passages, and the reverse.
* **Security in one module.** `safety.py` neutralizes input, issues
  per-request delimiters and a canary, and checks answers. The engine
  always runs it before an answer is shown or stored.
* **Safe writes.** Temporary file, then `os.replace`. Downloads use
  `.part` files.
* **Downloads outlive dialogs.** The download service runs one download at
  a time on its own thread; closing Preferences does not stop it.
* **Windows.** `winsupport.prepare_runtime` runs before `import gi`.

## Persistence

Locations follow XDG on Linux and `%APPDATA%` / `%LOCALAPPDATA%` on
Windows. `XDG_CONFIG_HOME` and `XDG_DATA_HOME` override both.

| Item | Folder | Content |
|------|--------|---------|
| `settings.json` | config | Preferences |
| `chroma_db/` | data | Vector store |
| `index_manifest.json` | data | Indexed books and chunking parameters |
| `conversations.db` | data | Conversations (SQLite) |
| `models/` | data, or a folder you choose | Downloaded models |
| `istinbat.log` | data | Log of a console-less launch |
| `Books/` | Documents | Default books folder |

## Packaging

| Target | How |
|--------|-----|
| `.deb`, `.rpm` | `packaging/build.sh`. Ships the sources to `/opt/istinbat/src`; the shared `packaging/istinbat-setup-venv` (installed as `/usr/lib/istinbat/setup-venv`) creates `/opt/istinbat/venv` and installs the libraries |
| Arch | `packaging/arch/PKGBUILD`, built by `build-arch.sh` (and by `build.sh` where `makepkg` exists): two packages from one source, the same setup script, and a pacman hook that rebuilds the environment after a Python upgrade |
| Windows | `packaging/build-windows.ps1` compiles an Inno Setup installer carrying the GTK runtime, the Python installer, a wheelhouse and the VC++ runtime, then runs `scripts/install-windows.ps1` |

The Windows wheelhouse compiles llama.cpp from source (`-DGGML_NATIVE=OFF
-DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON`), which needs the Visual
Studio Build Tools (C++ workload), and `scripts/llama_cpu_check.py` fails the
build when the result needs AVX-512. `build-windows.ps1 -PrebuiltLlama` takes
the maintainers' wheel instead (faster, but it is only checked, and warned
about). `install-windows.ps1` runs the same check on the wheel that ends up
installed. Over an older installation, whose wheel needs AVX-512 and which pip
would keep, it puts the installer's own wheel in place; for a wheel that it
downloads it compiles one for the machine when the processor lacks AVX-512.

Each Linux format has an `istinbat` (CPU) and an `istinbat-cuda` variant.
The package records the variant in `/opt/istinbat/variant`; the setup script
reads it. The CPU variant installs CPU-only PyTorch first; the CUDA variant
compiles llama.cpp with CUDA. The script is the same for all three formats:
it keeps the install going when a library cannot be had (it then installs the
libraries one at a time and names the one that failed), retries downloads,
limits the compile to four cores, and clears what pip leaves in
`/opt/istinbat/src`. A failure of the setup never fails the package install:
the files are in place and the message says what to fix.

## Testing and CI

The `tests/` suite runs with pytest, without models. It covers the engine,
the prompt-injection defenses, storage, downloads, the GUI and the Windows
packaging scripts.

* **Every push and pull request:** `linux`, `windows-core`, `windows-gtk`,
  `installer`, `linux-packages` (builds the `.deb` and `.rpm`, and with
  `packaging/check-installed.sh` installs, starts, upgrades and removes them
  in a clean container of Ubuntu 24.04, Debian 13, Fedora 44 and the newest
  Fedora; that last one may fail without failing the workflow, and may go
  without the libraries that depend on PyTorch until they have a build for
  its Python).
* **Manual:** `windows-installer-run`, `windows-full-install`.
* **With your own model:** `scripts/injection_check.py` measures how the
  model resists attacks; see [SECURITY.md](SECURITY.md).
