# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Discovery and loading of book files: text, PDF and Word files in the books folder."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .readers import BOOK_EXTENSIONS, TextCache, Unreadable, is_book_file, read_book

__all__ = [
    "BOOK_EXTENSIONS", "BookFile", "BookScan", "UnreadableFile", "book_name", "load_book_files", "scan_book_files",
]


def book_name(path: str) -> str:
    """Return a book's display name: its file name without the extension."""
    return os.path.splitext(os.path.basename(path))[0]


@dataclass(frozen=True)
class BookFile:
    path: str
    content: str

    @property
    def name(self) -> str:
        return book_name(self.path)


@dataclass(frozen=True)
class UnreadableFile:
    """A book file that gave no text, and why."""

    path: str
    reason: Unreadable

    @property
    def name(self) -> str:
        return book_name(self.path)


@dataclass
class BookScan:
    books: list[BookFile] = field(default_factory=list)
    unreadable: list[UnreadableFile] = field(default_factory=list)

    @property
    def paths(self) -> set[str]:
        """Every book file that is on disk, readable or not."""
        return {book.path for book in self.books} | {item.path for item in self.unreadable}


def scan_book_files(books_dir: str, cache_dir: str | None = None) -> BookScan:
    """Read every book file below ``books_dir`` (text, PDF and Word), in a stable order.

    A file that gives no text (a scanned PDF, a protected or damaged file) is reported in ``unreadable`` instead of
    being skipped silently. With ``cache_dir`` the text of PDF and Word files is kept between scans, and the text of
    files that are gone is dropped from it.
    """
    cache = TextCache(cache_dir) if cache_dir else None
    scan = BookScan()
    for root, directories, file_names in os.walk(books_dir):
        directories.sort()
        for file_name in sorted(file_names):
            if not is_book_file(file_name):
                continue
            path = os.path.join(root, file_name)
            reading = read_book(path, cache)
            if reading.text is not None:
                scan.books.append(BookFile(path, reading.text))
            else:
                scan.unreadable.append(UnreadableFile(path, reading.problem or Unreadable.DAMAGED))
    if cache is not None:
        cache.prune(scan.paths)
    return scan


def load_book_files(books_dir: str, cache_dir: str | None = None) -> list[BookFile]:
    """Return the books of ``books_dir`` whose text could be read."""
    return scan_book_files(books_dir, cache_dir).books
