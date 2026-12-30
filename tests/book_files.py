# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Makers of PDF and Word files for the tests: real files, built with the same libraries the application reads with."""

import zipfile
from pathlib import Path

import pymupdf

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


# -- Makers of test files ------------------------------------------------------

def make_pdf(path: Path, *pages: str) -> Path:
    document = pymupdf.open()
    for text in pages:
        page = document.new_page()
        page.insert_textbox(pymupdf.Rect(40, 40, 555, 800), text, fontsize=12)
    document.save(str(path))
    document.close()
    return path


def make_scanned_pdf(path: Path, pages: int = 3) -> Path:
    """A PDF whose pages are only pictures, like the scan of a book."""
    document = pymupdf.open()
    picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 200), False)
    picture.set_rect(picture.irect, (200, 200, 200))
    for _ in range(pages):
        document.new_page().insert_image(pymupdf.Rect(50, 50, 400, 400), pixmap=picture)
    document.save(str(path))
    document.close()
    return path


def make_docx(path: Path, body: str, *, extra: dict[str, str] | None = None) -> Path:
    document = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W}" xmlns:mc="{MC}"><w:body>{body}</w:body></w:document>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", document)
        for name, content in (extra or {}).items():
            archive.writestr(name, content)
    return path


def paragraph(*runs: str) -> str:
    return "<w:p>" + "".join(f"<w:r><w:t xml:space='preserve'>{run}</w:t></w:r>" for run in runs) + "</w:p>"
