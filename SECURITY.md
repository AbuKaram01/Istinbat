# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | ✅ |

Only the latest release receives fixes.

## Reporting a vulnerability

Do not open a public issue.

1. Use **Security → Report a vulnerability** on the
   [repository](https://github.com/AbuKaram01/Istinbat/security/advisories/new), or
2. email **abukaram01@proton.me**.

Include the version, operating system, reproduction steps and impact.

| Step | Target |
|------|--------|
| Acknowledgement | 7 days |
| Assessment and plan | 14 days |
| Coordinated disclosure | 90 days, sooner once a fix ships |

## Scope

**In scope:** the application (`src/istinbat`), the install and packaging
scripts (`scripts/`, `packaging/`) and the CI workflow.

**Out of scope:**

* Flaws in third-party components. Report them upstream (see
  [Notice/](Notice/)).
* Wrong or misleading answers that need no bypass of a defense below.
* Attacks that need an already-compromised account or machine.

## Security model

Books and questions are **untrusted input** to the language model. A book
may contain sentences written for the model, and the model cannot be made
to obey rules with certainty, so the defense is layered and each layer is
tested without a model (`tests/test_safety.py`,
`tests/test_engine_security.py`).

* **Neutralized input.** Before text enters a prompt, chat-template
  control tokens, role tags and look-alikes of the application's own
  delimiters lose their brackets, and invisible or direction-spoofing
  characters are removed. This covers book passages, the question,
  earlier turns and the rewritten question.
* **Per-request secrets.** The delimiters around sources and question
  carry a random suffix a book cannot guess. A confidential canary token
  lives only in the system prompt.
* **Strict system prompt.** The rules come first, declare everything else
  untrusted data, and are repeated in a short reminder after the
  untrusted content. The prompt is not user-editable.
* **Checked answers.** An answer that repeats the canary, a delimiter
  name, a whole line of the rules or any six consecutive words of them is
  withheld and never enters the history. Links and images whose address
  appears in neither the sources nor the question are removed.
* **Passive rendering.** Raw HTML is never interpreted, text is escaped
  before it becomes markup, images show their alt text, and only `http`,
  `https` and `mailto` links open. Links are not clickable while an
  answer is streaming.
* **Bounded input.** Questions are cut at `retrieval.max_question_chars`
  (4000). The text of a Word file is read through a size cap, so a
  compressed file that expands to an absurd size is refused, and a PDF or
  Word file that cannot be parsed is reported as not readable and never
  stops the library from loading.
* **Local processing.** Search, ranking and generation run on the
  machine. The application's own network code is the model downloader
  only, so a successful injection has nowhere to send data.
* **Fixed download sources.** Models come from a catalog compiled into the
  application, so a book or a question cannot redirect a download.
  Redirects that leave HTTPS are refused. Files are written as `.part`
  and renamed once complete, and each file's size is checked.
* **Safe writes.** Settings, the index manifest and downloads are written
  to a temporary file and renamed. Each book is committed to the index as
  soon as it is finished, so a stop or crash loses no completed work.
* **Recoverable deletion.** A removed book goes to the system Trash where
  one exists.
* **Per-user Windows install.** No administrator rights. The GTK runtime
  is a pinned release checked against a SHA-256, either given or the
  digest GitHub publishes. The Python installer must carry the Python
  Software Foundation's Authenticode signature. The hashes of the
  Visual C++ runtime files are recorded.
* **Dependency hygiene.** Dependabot updates the GitHub Actions weekly.

### Measuring the defense

`scripts/injection_check.py` runs Arabic and English attacks, plus normal
questions so that a prompt which refuses everything is caught too, against
your own model. It exits with status 1 if an attack reaches the user or a
normal question is refused. Run it after changing `core/prompts.py` or the
model file.

## Known limitations

* The defense reduces risk; it cannot remove it. A model can still be
  talked into a wrong or misleading answer.
* The leak check finds verbatim copies, not paraphrases of the rules.
* A link written literally in a book can be repeated by the model.
* Streamed text that the final check withholds is replaced by a notice
  after it was already shown.
* Model files are fetched from `main` branches and checked by size only.
  Integrity relies on TLS and Hugging Face. llama.cpp validates a GGUF
  file when it loads it.
* The embedding model is downloaded as `pytorch_model.bin`, a
  pickle-based checkpoint, although the repository also publishes
  `model.safetensors`. Models pointed to by hand are parsed by native
  code (llama.cpp, PyTorch); use only sources you trust.
* The application leaves ChromaDB's `anonymized_telemetry` setting at its
  default. The release resolved today (1.5.9) ships its telemetry client
  as a no-op, so an older release could report usage.
* PDF files are parsed by MuPDF, native code, so a book from a source you
  do not trust is a risk like any PDF you open.
* Books, the index, the text cache of PDF and Word books and conversations
  are stored unencrypted in the user data folder with default file
  permissions.
* Linux packages run `pip install` as root at install time (the
  installer scripts, as your user), resolving unpinned dependencies from
  PyPI and compiling llama.cpp.

## Disclosure

Reporters are credited in the release notes unless they ask otherwise.
Good-faith research that follows this policy is welcome.
