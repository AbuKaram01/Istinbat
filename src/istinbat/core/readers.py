# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Reading the text of a book file: plain text, PDF (with a text layer) and Word (``.docx``).

The core never produces display text, so a file that cannot be read comes back with a stable reason that the
interface translates.

PDF and Word files are slow to read compared with a text file, and the library is scanned every time its page is
opened, so their text is kept in a small cache (one JSON file per book, valid while the book's size and
modification time are the same).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from enum import Enum
from typing import IO
from xml.etree import ElementTree

TEXT_EXTENSION = ".txt"
PDF_EXTENSION = ".pdf"
WORD_EXTENSION = ".docx"
BOOK_EXTENSIONS = (TEXT_EXTENSION, PDF_EXTENSION, WORD_EXTENSION)

# Bump when the way text is taken out of a file changes: the cached text is read again and, if it differs,
# the book is indexed again.
READER_VERSION = 1

_MAX_WORD_XML_BYTES = 256 * 1024 * 1024      # The text of a Word file, uncompressed: a guard against zip bombs.
_MIN_PDF_CHARS = 20                           # Below this much text a PDF has none worth indexing ...
_MIN_PDF_CHARS_PER_PAGE = 5                   # ... and so does one with only a page number on each page.
_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"   # The container of a password-protected Word file.
_ENCRYPTED_MARKER = "EncryptedPackage".encode("utf-16-le")
_OLE_SCAN_BYTES = 16 * 1024 * 1024

_WORD_NAMESPACES = (
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/wordprocessingml/main",
)
_MARKUP_COMPATIBILITY = "http://schemas.openxmlformats.org/markup-compatibility/2006"

# Control characters (not the line break and the tab), the marks that only steer the direction of text, and the
# byte order mark.
_NOISE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
# Presentation forms: Latin ligatures ("fi") and the Arabic letters in their joined shapes, which some PDFs store
# instead of the letters themselves. They would never match a search for the plain letters.
_LEADING_PUNCTUATION = re.compile(r"^([.!?:;\u060c\u061b\u061f]{1,3})([\u0620-\u064a].*)$", re.MULTILINE)
_PRESENTATION_FORMS = re.compile("[\ufb00-\ufb06\ufb50-\ufdff\ufe70-\ufefc]+")


class Unreadable(str, Enum):
    """Why a book file gave no text."""

    NO_TEXT = "no_text"              # A scanned PDF (pictures of pages), or a document with nothing in it.
    ENCRYPTED = "encrypted"          # Protected by a password.
    DAMAGED = "damaged"              # It cannot be opened, or read, as the kind of file its name says.
    UNAVAILABLE = "unavailable"      # The library that reads this kind of file is not installed.


@dataclass(frozen=True)
class Reading:
    """The outcome of reading one file: its text, or the reason there is none."""

    text: str | None = None
    problem: Unreadable | None = None


def book_extension(path: str) -> str:
    """Return the file's extension in lower case, with its dot."""
    return os.path.splitext(path)[1].lower()


def is_book_file(file_name: str) -> bool:
    """Return whether a file of this name is a book. Word's temporary ``~$`` owner files are not."""
    return book_extension(file_name) in BOOK_EXTENSIONS and not file_name.startswith("~$")


def clean_text(text: str) -> str:
    """Remove what only gets in the way of searching, and fold presentation forms into plain letters."""
    text = _NOISE.sub("", text)
    return _PRESENTATION_FORMS.sub(lambda match: unicodedata.normalize("NFKC", match.group()), text)


def _mend_punctuation(text: str) -> str:
    """Put the full stop (or comma) that a PDF line starts with at the end of that line.

    In right-to-left text the last glyph of a line is the one on its left edge, and PDF readers often hand it over
    first. No Arabic line really starts with a full stop followed by a letter, so it is the line's own ending.
    """
    return _LEADING_PUNCTUATION.sub(r"\2\1", text)


# -- The readers ---------------------------------------------------------------

def _read_plain_text(path: str) -> Reading:
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            return Reading(text=handle.read())
    except OSError:
        return Reading(problem=Unreadable.DAMAGED)


def _read_pdf(path: str) -> Reading:
    try:
        import pymupdf
    except ImportError:
        return Reading(problem=Unreadable.UNAVAILABLE)

    try:
        pymupdf.TOOLS.mupdf_display_errors(False)        # MuPDF reports a damaged page on the console otherwise.
        pymupdf.TOOLS.mupdf_display_warnings(False)
        flags = pymupdf.TEXTFLAGS_TEXT | pymupdf.TEXT_DEHYPHENATE
        with pymupdf.open(path) as document:
            if document.needs_pass:
                return Reading(problem=Unreadable.ENCRYPTED)
            pages: list[str] = []
            failed = 0
            for page in document:
                try:
                    pages.append(page.get_text("text", flags=flags))
                except Exception:       # One bad page must not cost the whole book.
                    failed += 1
            page_count = document.page_count
    except Exception:
        return Reading(problem=Unreadable.DAMAGED)

    text = _mend_punctuation(clean_text("\n\n".join(pages)))
    letters = sum(1 for character in text if not character.isspace())
    if letters < max(_MIN_PDF_CHARS, _MIN_PDF_CHARS_PER_PAGE * page_count):
        return Reading(problem=Unreadable.DAMAGED if failed and failed == page_count else Unreadable.NO_TEXT)
    return Reading(text=text)


class _TooLarge(Exception):
    pass


class _CappedStream:
    """Passes on at most ``limit`` bytes of a stream, then fails."""

    def __init__(self, stream: IO[bytes], limit: int) -> None:
        self._stream = stream
        self._left = limit

    def read(self, size: int = -1) -> bytes:
        data = self._stream.read(size)
        self._left -= len(data)
        if self._left < 0:
            raise _TooLarge
        return data


def _word_tag(tag: str) -> tuple[str, str]:
    namespace, _, name = tag[1:].partition("}") if tag.startswith("{") else ("", "", tag)
    return namespace, name


def _word_paragraphs(stream: IO[bytes]) -> list[str]:
    """Return the paragraphs of a Word document's body, in order (tables and text boxes included)."""
    paragraphs: list[str] = []
    open_paragraphs: list[list[str]] = []      # Paragraphs nest: a text box sits inside the paragraph that holds it.
    fallback_depth = 0                          # Word repeats a text box in an old format inside a "Fallback".
    for event, element in ElementTree.iterparse(stream, events=("start", "end")):
        namespace, name = _word_tag(element.tag)
        if namespace == _MARKUP_COMPATIBILITY and name == "Fallback":
            fallback_depth += 1 if event == "start" else -1
            continue
        if fallback_depth or namespace not in _WORD_NAMESPACES:
            continue
        if event == "start":
            if name == "p":
                open_paragraphs.append([])
            continue
        if name == "p":
            text = "".join(open_paragraphs.pop() if open_paragraphs else []).strip()
            if text:
                paragraphs.append(text)
            element.clear()
        elif open_paragraphs:
            if name == "t":
                open_paragraphs[-1].append(element.text or "")
            elif name == "tab":
                open_paragraphs[-1].append("\t")
            elif name in ("br", "cr"):
                open_paragraphs[-1].append("\n")
            elif name == "noBreakHyphen":
                open_paragraphs[-1].append("-")
    return paragraphs


def _is_encrypted_word_file(path: str) -> bool:
    """A password-protected Word file is not a zip but an older container that holds an encrypted package."""
    try:
        with open(path, "rb") as handle:
            if handle.read(len(_OLE_SIGNATURE)) != _OLE_SIGNATURE:
                return False
            return _ENCRYPTED_MARKER in handle.read(_OLE_SCAN_BYTES)
    except OSError:
        return False


def _read_word(path: str) -> Reading:
    try:
        with zipfile.ZipFile(path) as archive, archive.open("word/document.xml") as member:
            paragraphs = _word_paragraphs(_CappedStream(member, _MAX_WORD_XML_BYTES))
    except zipfile.BadZipFile:
        return Reading(problem=Unreadable.ENCRYPTED if _is_encrypted_word_file(path) else Unreadable.DAMAGED)
    except (OSError, KeyError, ElementTree.ParseError, _TooLarge, ValueError, RuntimeError, NotImplementedError):
        return Reading(problem=Unreadable.DAMAGED)

    text = clean_text("\n".join(paragraphs))
    if not text.strip():
        return Reading(problem=Unreadable.NO_TEXT)
    return Reading(text=text)


_READERS = {TEXT_EXTENSION: _read_plain_text, PDF_EXTENSION: _read_pdf, WORD_EXTENSION: _read_word}


# -- The cache -----------------------------------------------------------------

class TextCache:
    """The text of PDF and Word files already read, one JSON file each, valid while the file is unchanged."""

    def __init__(self, directory: str) -> None:
        self._directory = directory

    @staticmethod
    def _key(path: str) -> str:
        identity = os.path.normcase(os.path.abspath(path))
        return hashlib.sha256(identity.encode("utf-8", errors="surrogatepass")).hexdigest()[:40]

    def _entry(self, path: str) -> str:
        return os.path.join(self._directory, self._key(path) + ".json")

    def get(self, path: str, size: int, modified: int) -> Reading | None:
        try:
            with open(self._entry(path), encoding="utf-8") as handle:
                data = json.load(handle)
            if (data["version"], data["size"], data["modified"]) != (READER_VERSION, size, modified):
                return None
            problem = data["problem"]
            return Reading(data["text"], Unreadable(problem) if problem else None)
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def put(self, path: str, size: int, modified: int, reading: Reading) -> None:
        data = {
            "version": READER_VERSION, "size": size, "modified": modified,
            "text": reading.text, "problem": reading.problem.value if reading.problem else None,
        }
        entry = self._entry(path)
        try:
            os.makedirs(self._directory, exist_ok=True)
            with open(entry + ".tmp", "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False)
            os.replace(entry + ".tmp", entry)
        except OSError:
            pass        # The cache only saves time: a full disk must not stop the library from loading.

    def prune(self, paths: set[str]) -> None:
        """Forget the text of every file that is not in ``paths`` any more."""
        keep = {self._key(path) + ".json" for path in paths}
        try:
            names = os.listdir(self._directory)
        except OSError:
            return
        for name in names:
            if name.endswith((".json", ".tmp")) and name not in keep:
                try:
                    os.remove(os.path.join(self._directory, name))
                except OSError:
                    continue


def read_book(path: str, cache: TextCache | None = None) -> Reading:
    """Read one book file; PDF and Word files go through ``cache`` when there is one."""
    extension = book_extension(path)
    read = _READERS.get(extension)
    if read is None:
        return Reading(problem=Unreadable.DAMAGED)
    if cache is None or extension == TEXT_EXTENSION:
        return read(path)
    try:
        status = os.stat(path)
    except OSError:
        return Reading(problem=Unreadable.DAMAGED)
    size, modified = status.st_size, status.st_mtime_ns
    cached = cache.get(path, size, modified)
    if cached is not None:
        return cached
    reading = read(path)
    if reading.problem is not Unreadable.UNAVAILABLE:      # Installing the library fixes that one: do not remember it.
        cache.put(path, size, modified, reading)
    return reading
