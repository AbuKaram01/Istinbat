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
| `books.py`, `chunking.py`, `sentences.py` | Book discovery, sentence-aligned overlapping chunks |
| `arabic.py`, `tokenizer.py`, `language.py` | Arabic normalization and light stemming, keyword tokens, language detection |
| `retrieval.py` | `Retriever`: vector search, BM25, rank fusion, reranking |
| `rewriting.py`, `history.py` | Follow-up rewriting; in-memory turns for it |
| `prompts.py`, `safety.py` | Prompts in Arabic and English; prompt-injection defenses |
| `generation.py` | Answer generation with streaming and cancellation |
| `models.py` | Opens ChromaDB and loads the models; heavy imports deferred |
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
| `.deb`, `.rpm` | `packaging/build.sh`. Ships the sources to `/opt/istinbat/src`; the install script creates `/opt/istinbat/venv` and installs the libraries |
| Arch | `packaging/arch/PKGBUILD`, built by `build-arch.sh`: two packages from one source |
| Windows | `packaging/build-windows.ps1` compiles an Inno Setup installer carrying the GTK runtime, the Python installer, a wheelhouse and the VC++ runtime, then runs `scripts/install-windows.ps1` |

Each Linux format has an `istinbat` (CPU) and an `istinbat-cuda` variant.
The CPU variant installs CPU-only PyTorch first; the CUDA variant compiles
llama.cpp with CUDA.

## Testing and CI

The `tests/` suite runs with pytest, without models. It covers the engine,
the prompt-injection defenses, storage, downloads, the GUI and the Windows
packaging scripts.

* **Every push and pull request:** `linux`, `windows-core`, `windows-gtk`,
  `installer`.
* **Manual:** `windows-installer-run`, `windows-full-install`.
* **With your own model:** `scripts/injection_check.py` measures how the
  model resists attacks; see [SECURITY.md](SECURITY.md).
