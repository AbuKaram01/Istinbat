# Istinbat (استنباط)

*Ask your books.*

An offline desktop app that answers questions about your Arabic and
English books, with answers drawn only from their text. Search, ranking
and generation all run on your computer.

## Why Istinbat?

* **Fully offline:** No cloud service, account or API key. The only
  network use is downloading models.
* **Grounded answers:** Every answer comes from your books and lists the
  passages it was drawn from.
* **Built for Arabic:** Search combines meaning (vector) and keyword
  (BM25) matching, with Arabic normalization and light stemming, then
  fuses and reranks the results. Books and questions can be in either
  language.
* **Hardened against prompt injection:** A book cannot take control of
  the model, and every answer is checked before it is shown.
  See [SECURITY.md](SECURITY.md).
* **Made for a growing library:** Indexing is incremental and saved book
  by book, conversations are stored locally, and each conversation can be
  limited to chosen books.

## What it does

**Chat:** Ask a question and get an answer with its sources. Follow-ups
such as "and its types?" are rewritten into complete questions first.
Conversations are saved, can be exported as Markdown, and can be deleted
automatically after a period you choose.

**Library:** Add books to your books folder, press **Index**, and only
new or modified books are processed. A removed book goes to the Trash and
leaves the index.

**Books:** Istinbat reads text (`.txt`), PDF and Word (`.docx`) files. A
PDF needs a text layer: a scanned book is only pictures of pages, so it is
listed as not readable, and has to be converted first with
[KaramTC](https://github.com/AbuKaram01/KaramTC), which runs OCR on
scanned pages and saves a `.txt` file. Password-protected files and the old
Word format (`.doc`, save it as `.docx`) are listed as not readable too.
Arabic text in a PDF depends on how the PDF was made: most files extract
correctly, but one that stores its letters in an unusual order (some fully
vowelled texts, for instance) can come out with letters out of place.

The interface is available in English and Arabic.

## Models

Downloaded from inside the app, with resume. The list is fixed.

| Role | Model | Size |
|------|-------|------|
| Embedding | `BAAI/bge-m3` | ≈ 2.3 GB |
| Reranking | `BAAI/bge-reranker-v2-m3` | ≈ 2.3 GB |
| Language | Gemma 4 E2B, Q4 / Q6 / Q8 | ≈ 3.2 / 4.7 / 5.3 GB |
| Language | Gemma 4 E4B, Q4 / Q6 / Q8 | ≈ 5.1 / 7.5 / 8.7 GB |

Models you already have can be selected in **Preferences** instead.

## Installation

Supported: Debian / Ubuntu, Fedora, Arch Linux (and derivatives) and
Windows 10 / 11 (64-bit).

### Windows

The installer `istinbat-<version>-windows-setup.exe` is built by CI and
kept as the `istinbat-windows-setup` artifact of every run. It carries
everything the program needs (GTK 4, libadwaita, Python, every library
and the Visual C++ runtime), installs per user without administrator
rights, and needs no internet connection; only the models are downloaded
later. Installing over an older version keeps your books, models, index
and conversations.

### Linux packages

```sh
./packaging/build.sh      # every format the machine has the tools for: dpkg-deb, rpmbuild, makepkg
sudo apt install ./packaging/dist/istinbat_0.1.0_amd64.deb
sudo dnf install ./packaging/dist/istinbat-0.1.0-1.x86_64.rpm
```

```sh
./packaging/build-arch.sh # Arch; run as a normal user
sudo pacman -U packaging/dist/istinbat-0.1.0-1-any.pkg.tar.zst
```

For NVIDIA GPUs, use the `istinbat-cuda` variant of the same package.

> **Note:** Packages ship no Python libraries. On install, a private
> environment is created in `/opt/istinbat/venv` and the libraries are
> installed from PyPI. This needs internet access and a C++ toolchain:
> `llama-cpp-python` is compiled, which takes a few minutes. The CPU
> variant installs the CPU-only build of PyTorch (about 200 MB).
> If that setup fails (no internet, no compiler), the package is still
> installed and says what to fix; run `sudo /usr/lib/istinbat/setup-venv`
> to try again. On Arch, a pacman hook rebuilds the environment when
> Python moves to a new minor version.

Every push installs the `.deb` on Ubuntu 24.04 and Debian 13 and the
`.rpm` on Fedora 44 and the newest Fedora, each in a clean container
(see `packaging/check-installed.sh`). The check starts the program,
reads a PDF and a Word file with the installed libraries, installs the
package again over itself and removes it.

### Install from a checkout

```sh
git clone https://github.com/AbuKaram01/Istinbat.git
cd Istinbat
./scripts/install-debian.sh [--cuda]   # Debian / Ubuntu
./scripts/install-arch.sh [--cuda]     # Arch and derivatives
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1 [-Cuda]
```

Each script installs the system packages, creates `.venv`, installs the
Python libraries, and adds an applications-menu entry for your user.

Requires Python 3.10+, GTK 4.14+ and libadwaita 1.5+ (Ubuntu 24.04,
Debian 13, Fedora 40 or newer; Arch; the gvsbuild runtime on Windows).

### Troubleshooting

**Windows error `0xC000001D` ("illegal instruction") while loading the
language model.** The llama.cpp library in use was compiled for CPU
instructions that your processor lacks (AVX-512 on an older Intel or AMD
chip). The installer built from this version adapts to the processor. If you
installed from source with `scripts\install-windows.ps1`, the script checks
the downloaded wheel and compiles llama.cpp for your machine when needed
(this needs the Visual Studio Build Tools). To force a particular backend,
set `ISTINBAT_CPU_VARIANT` to `x64`, `sse42`, `sandybridge`, `haswell` or
another name from `llama_cpp\lib\ggml-cpu-*.dll`.

## Usage

```sh
istinbat
```

1. **Download the models:** the Welcome Guide on first launch, or
   *Preferences → Download models*.
2. **Library:** open it from the main menu (the Welcome Guide's last page leads there too), choose your books
   folder, **Add Books**, press **Index**.
3. **Ask:** type a question in the chat.

Models load when first needed, not when the window opens.

| Setting | Meaning |
|---------|---------|
| Answer language | Same as the question, always Arabic, or always English |
| Rewrite follow-up questions | Always, short questions only, or off |
| Sources per answer | How many passages are shown and used |
| Context length | Characters of book text sent to the model; less is faster |
| CPU threads | Match your physical cores |
| Delete old conversations | Never, or after a number of days |
| Download folder | Where models are stored |

## Documentation

* [ARCHITECTURE.md](ARCHITECTURE.md): how the code is organised
* [SECURITY.md](SECURITY.md): security model and reporting
* [Notice/](Notice/): licenses of third-party components

## Built on

[llama.cpp](https://github.com/ggml-org/llama.cpp) ·
[ChromaDB](https://github.com/chroma-core/chroma) ·
[sentence-transformers](https://github.com/huggingface/sentence-transformers) ·
[PyMuPDF](https://github.com/pymupdf/PyMuPDF) ·
[rank-bm25](https://github.com/dorianbrown/rank_bm25) ·
[GTK 4](https://gtk.org) · [libadwaita](https://gnome.pages.gitlab.gnome.org/libadwaita/)

## Disclaimer

Istinbat drafts its answers with AI models, so an answer can be wrong,
incomplete or taken out of context. It is never legal, medical, financial
or religious advice (fatwas included). You are responsible for the books
you add and for how you use the results, and the software comes without
warranty. The full notice is the first page of the Welcome Guide (main
menu, **Welcome Guide**).

## License

AGPL-3.0-or-later — see [LICENSE](LICENSE).
