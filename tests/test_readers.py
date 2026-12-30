# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Reading PDF and Word books, the unreadable ones, and the cache of their text."""

import json
import os
import sys
import zipfile
from pathlib import Path

import pymupdf
import pytest
from book_files import make_docx, make_pdf, make_scanned_pdf, paragraph

from istinbat.core import readers
from istinbat.core.books import BookFile, book_name, load_book_files, scan_book_files
from istinbat.core.readers import (
    TextCache,
    Unreadable,
    clean_text,
    is_book_file,
    read_book,
)

ARABIC_PDF = Path(__file__).parent / "data" / "arabic_book.pdf"


# -- Which files are books ----------------------------------------------------

def test_book_files_are_text_pdf_and_word_in_any_letter_case():
    for name in ("a.txt", "a.pdf", "a.docx", "A.PDF", "b.Docx", "c.TXT"):
        assert is_book_file(name), name
    for name in ("a.doc", "a.odt", "a.epub", "a", "a.txt.bak", "notes.md"):
        assert not is_book_file(name), name


def test_the_temporary_owner_file_that_word_leaves_open_is_not_a_book():
    assert not is_book_file("~$report.docx")
    assert is_book_file("report~.docx")


def test_the_name_of_a_book_has_no_extension_whatever_its_kind():
    assert [book_name(f"/b/Name.{extension}") for extension in ("txt", "pdf", "docx")] == ["Name"] * 3


# -- Cleaning ------------------------------------------------------------------

def test_arabic_letters_in_their_joined_shapes_become_the_plain_letters():
    joined = "\ufe8d\ufedf\ufea4\ufe8e\ufeb3\ufeee\ufe8f"          # The letters of a word, as a PDF may store them.
    assert clean_text(joined) == "الحاسوب"
    assert clean_text("\ufefb") == "لا"                             # The lam-alef ligature becomes two letters.
    assert clean_text("\ufb01nd \ufb00") == "find ff"               # Latin ligatures too.


def test_cleaning_drops_direction_marks_and_control_characters_and_keeps_everything_else():
    assert clean_text("\u202bمرحبا\u202c \u200fworld\x00\ufeff\n\tend") == "مرحبا world\n\tend"


def test_an_ordinary_arabic_text_is_left_exactly_as_it_is():
    text = "الحاسوب جهاز إلكتروني، يعالج البيانات 123 (٤٥٦)."
    assert clean_text(text) == text


def test_a_full_stop_that_a_pdf_puts_first_on_a_line_goes_back_to_the_end_of_it():
    assert readers._mend_punctuation("جملة أولى\n.داخل النظام\n؟ماذا حدث") == "جملة أولى\nداخل النظام.\nماذا حدث؟"
    # Nothing else is touched: a stop before a Latin letter or a number, or in the middle of a line.
    untouched = ".NET framework\n.5 liters\nمعنى . وكلمات\n..."
    assert readers._mend_punctuation(untouched) == untouched


# -- PDF -----------------------------------------------------------------------

def test_a_pdf_gives_the_text_of_all_its_pages(tmp_path):
    path = make_pdf(tmp_path / "book.pdf", "The first page talks about computers and data.",
                    "The second page talks about libraries and books.")
    reading = read_book(str(path))
    assert reading.problem is None
    assert "first page talks about computers" in reading.text
    assert "second page talks about libraries" in reading.text
    assert reading.text.index("first page") < reading.text.index("second page")


def test_an_arabic_pdf_keeps_its_words_their_spaces_and_their_order():
    reading = read_book(str(ARABIC_PDF))
    assert reading.problem is None
    text = reading.text
    assert "الحاسوب جهاز إلكتروني يعالج البيانات بسرعة كبيرة." in text
    assert "المعلومات هي نتائج معالجة البيانات" in text
    assert "داخل النظام." in text                                       # The full stop is back at the end.
    assert "تخزن الملفات في الذاكرة الدائمة ويقرأ المستخدم الكتاب من الشاشة بسهولة." in text
    assert "The computer is an electronic device" in text
    assert "الصفحة الثانية: المكتبة تحتوي على كتب كثيرة" in text
    assert text.index("كتاب الحاسوب") < text.index("الصفحة الثانية")


def test_the_arabic_pdf_gets_indexed_as_sentences_a_search_could_match():
    from istinbat.core.chunking import build_chunks
    from istinbat.core.settings import IndexingConfig

    chunks = build_chunks(read_book(str(ARABIC_PDF)).text, str(ARABIC_PDF), IndexingConfig(min_chunk_chars=50))
    joined = " ".join(chunk.normalized_text for chunk in chunks)
    assert "الحاسوب جهاز الكتروني" in joined
    assert {chunk.source for chunk in chunks} == {"arabic_book"}


def test_a_pdf_of_scanned_pages_is_reported_as_having_no_text(tmp_path):
    reading = read_book(str(make_scanned_pdf(tmp_path / "scan.pdf")))
    assert reading.text is None and reading.problem is Unreadable.NO_TEXT


def test_a_pdf_with_only_a_page_number_on_each_page_counts_as_a_scan(tmp_path):
    path = make_pdf(tmp_path / "numbers.pdf", *[str(number) for number in range(1, 9)])
    assert read_book(str(path)).problem is Unreadable.NO_TEXT


def test_a_short_pdf_that_has_text_is_a_book(tmp_path):
    path = make_pdf(tmp_path / "note.pdf", "A short note, but a real one.")
    assert read_book(str(path)).text.strip().startswith("A short note")


def test_a_pdf_with_a_password_is_reported_as_protected(tmp_path):
    plain = make_pdf(tmp_path / "plain.pdf", "Secret text that nobody can read without the password.")
    document = pymupdf.open(str(plain))
    protected = tmp_path / "protected.pdf"
    document.save(str(protected), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="open", owner_pw="own")
    document.close()
    reading = read_book(str(protected))
    assert reading.text is None and reading.problem is Unreadable.ENCRYPTED


@pytest.mark.parametrize("content", [b"", b"this is not a pdf at all", b"%PDF-1.7\n\x00\x01\x02 truncated"])
def test_a_damaged_pdf_is_reported_and_never_raises(tmp_path, content):
    path = tmp_path / "broken.pdf"
    path.write_bytes(content)
    reading = read_book(str(path))
    assert reading.text is None and reading.problem is Unreadable.DAMAGED


def test_a_missing_file_is_reported_as_unreadable(tmp_path):
    for name in ("gone.pdf", "gone.docx", "gone.txt"):
        assert read_book(str(tmp_path / name)).problem is Unreadable.DAMAGED


def test_without_the_pdf_library_a_pdf_says_so_and_the_other_books_still_read(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "pymupdf", None)               # Makes "import pymupdf" fail.
    path = make_pdf_bytes(tmp_path)
    assert read_book(str(path)).problem is Unreadable.UNAVAILABLE
    docx = make_docx(tmp_path / "w.docx", paragraph("Still readable."))
    assert read_book(str(docx)).text == "Still readable."


def make_pdf_bytes(folder: Path) -> Path:
    # Built before the library is made unavailable would be simpler, but any bytes will do: it is never opened.
    path = folder / "any.pdf"
    path.write_bytes(b"%PDF-1.4\n")
    return path


# -- Word ----------------------------------------------------------------------

def test_a_word_file_gives_its_paragraphs_in_order(tmp_path):
    path = make_docx(tmp_path / "a.docx", paragraph("الحاسوب جهاز إلكتروني.") + paragraph("The second ", "paragraph."))
    assert read_book(str(path)).text == "الحاسوب جهاز إلكتروني.\nThe second paragraph."


def test_runs_tabs_and_line_breaks_inside_a_paragraph_are_put_together(tmp_path):
    body = "<w:p><w:r><w:t>one</w:t></w:r><w:r><w:tab/><w:t>two</w:t><w:br/><w:t>three</w:t></w:r>" \
           "<w:r><w:noBreakHyphen/><w:t>four</w:t></w:r></w:p>"
    assert read_book(str(make_docx(tmp_path / "a.docx", body))).text == "one\ttwo\nthree-four"


def test_tables_hyperlinks_and_tracked_insertions_are_read_but_deleted_text_is_not(tmp_path):
    body = (
        "<w:tbl><w:tr><w:tc>" + paragraph("cell one") + "</w:tc>"
        "<w:tc>" + paragraph("cell two") + "</w:tc></w:tr></w:tbl>"
        "<w:p><w:hyperlink><w:r><w:t>a link</w:t></w:r></w:hyperlink>"
        "<w:ins><w:r><w:t> inserted</w:t></w:r></w:ins>"
        "<w:del><w:r><w:delText> removed</w:delText></w:r></w:del></w:p>"
    )
    text = read_book(str(make_docx(tmp_path / "a.docx", body))).text
    assert text == "cell one\ncell two\na link inserted"


def test_a_text_box_is_read_once_although_word_keeps_a_second_copy_of_it(tmp_path):
    box = "<w:p><w:r><w:t>inside the box</w:t></w:r></w:p>"
    body = (
        "<w:p><w:r><w:t>before </w:t></w:r>"
        f"<mc:AlternateContent><mc:Choice><w:r><w:txbxContent>{box}</w:txbxContent></w:r></mc:Choice>"
        f"<mc:Fallback><w:r><w:txbxContent>{box}</w:txbxContent></w:r></mc:Fallback></mc:AlternateContent>"
        "<w:r><w:t>after</w:t></w:r></w:p>"
    )
    text = read_book(str(make_docx(tmp_path / "a.docx", body))).text
    assert text.count("inside the box") == 1
    assert "before after" in text


def test_text_outside_the_wordprocessing_namespace_is_ignored(tmp_path):
    body = "<w:p><w:r><w:t>real</w:t></w:r></w:p><p><t>not word text</t></p>"
    assert read_book(str(make_docx(tmp_path / "a.docx", body))).text == "real"


def test_a_word_file_with_nothing_in_it_has_no_text(tmp_path):
    assert read_book(str(make_docx(tmp_path / "a.docx", "<w:p/><w:p><w:r><w:t>  </w:t></w:r></w:p>"))).problem \
        is Unreadable.NO_TEXT


def test_a_file_that_is_not_a_word_file_is_reported_as_damaged(tmp_path):
    path = tmp_path / "a.docx"
    path.write_bytes(b"just some text")
    assert read_book(str(path)).problem is Unreadable.DAMAGED


def test_a_zip_without_a_document_part_or_with_broken_xml_is_damaged(tmp_path):
    empty = tmp_path / "empty.docx"
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("other.xml", "<x/>")
    assert read_book(str(empty)).problem is Unreadable.DAMAGED

    broken = tmp_path / "broken.docx"
    with zipfile.ZipFile(broken, "w") as archive:
        archive.writestr("word/document.xml", "<w:document><w:body><w:p>")
    assert read_book(str(broken)).problem is Unreadable.DAMAGED


def test_a_word_file_with_a_password_is_reported_as_protected(tmp_path):
    path = tmp_path / "locked.docx"
    # What Word writes: not a zip but an old-style container with an "EncryptedPackage" stream.
    path.write_bytes(readers._OLE_SIGNATURE + b"\x00" * 64 + "EncryptedPackage".encode("utf-16-le") + b"\x00" * 64)
    reading = read_book(str(path))
    assert reading.text is None and reading.problem is Unreadable.ENCRYPTED


def test_an_old_word_file_renamed_to_docx_is_damaged_not_protected(tmp_path):
    path = tmp_path / "old.docx"
    path.write_bytes(readers._OLE_SIGNATURE + b"\x00" * 256 + "WordDocument".encode("utf-16-le"))
    assert read_book(str(path)).problem is Unreadable.DAMAGED


def test_a_word_file_whose_text_is_absurdly_large_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(readers, "_MAX_WORD_XML_BYTES", 2000)
    path = make_docx(tmp_path / "bomb.docx", paragraph("x" * 5000))
    assert read_book(str(path)).problem is Unreadable.DAMAGED


# -- Plain text ----------------------------------------------------------------

def test_a_text_file_is_read_as_before(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("نص عربي\nand English", encoding="utf-8")
    assert read_book(str(path)).text == "نص عربي\nand English"


def test_an_empty_text_file_is_still_a_book_with_no_passages(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("", encoding="utf-8")
    assert read_book(str(path)).text == ""


# -- The cache -----------------------------------------------------------------

@pytest.fixture
def counting(monkeypatch):
    """Counts how often each kind of file is really read."""
    calls = {"pdf": 0, "docx": 0}
    for extension, key in ((".pdf", "pdf"), (".docx", "docx")):
        original = readers._READERS[extension]

        def counted(path, _original=original, _key=key):
            calls[_key] += 1
            return _original(path)
        monkeypatch.setitem(readers._READERS, extension, counted)
    return calls


def test_a_file_that_has_not_changed_is_not_read_twice(tmp_path, counting):
    cache = TextCache(str(tmp_path / "cache"))
    pdf = make_pdf(tmp_path / "a.pdf", "Some text that is long enough to be a book.")
    docx = make_docx(tmp_path / "a.docx", paragraph("Word text."))
    first = [read_book(str(path), cache) for path in (pdf, docx)]
    second = [read_book(str(path), cache) for path in (pdf, docx)]
    assert first == second and all(reading.text for reading in second)
    assert counting == {"pdf": 1, "docx": 1}


def test_a_file_that_changed_is_read_again(tmp_path, counting):
    cache = TextCache(str(tmp_path / "cache"))
    path = make_docx(tmp_path / "a.docx", paragraph("old text"))
    assert read_book(str(path), cache).text == "old text"
    make_docx(path, paragraph("new text, a different length"))
    assert read_book(str(path), cache).text == "new text, a different length"
    assert counting["docx"] == 2


def test_a_same_size_edit_with_a_new_modification_time_is_read_again(tmp_path, counting):
    cache = TextCache(str(tmp_path / "cache"))
    path = make_docx(tmp_path / "a.docx", paragraph("aaaa"))
    read_book(str(path), cache)
    stamp = path.stat().st_mtime_ns
    os.utime(path, ns=(stamp + 5_000_000_000, stamp + 5_000_000_000))
    read_book(str(path), cache)
    assert counting["docx"] == 2


def test_a_scanned_pdf_is_remembered_too_so_it_is_not_searched_for_text_again(tmp_path, counting):
    cache = TextCache(str(tmp_path / "cache"))
    path = make_scanned_pdf(tmp_path / "scan.pdf")
    assert read_book(str(path), cache).problem is Unreadable.NO_TEXT
    assert read_book(str(path), cache).problem is Unreadable.NO_TEXT
    assert counting["pdf"] == 1


def test_a_missing_library_is_not_remembered(tmp_path, monkeypatch):
    cache = TextCache(str(tmp_path / "cache"))
    path = make_pdf(tmp_path / "a.pdf", "Text that a reader will find once the library is there.")
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "pymupdf", None)
        assert read_book(str(path), cache).problem is Unreadable.UNAVAILABLE
    assert "Text that a reader" in read_book(str(path), cache).text


def test_a_cache_file_that_is_damaged_or_from_another_version_is_ignored(tmp_path, counting):
    cache_dir = tmp_path / "cache"
    cache = TextCache(str(cache_dir))
    path = make_docx(tmp_path / "a.docx", paragraph("real text"))
    read_book(str(path), cache)
    (entry,) = cache_dir.glob("*.json")

    entry.write_text("{ not json", encoding="utf-8")
    assert read_book(str(path), cache).text == "real text"

    data = json.loads(entry.read_text(encoding="utf-8"))
    data.update(version=readers.READER_VERSION + 1, text="stale text")
    entry.write_text(json.dumps(data), encoding="utf-8")
    assert read_book(str(path), cache).text == "real text"
    assert counting["docx"] == 3


def test_an_unwritable_cache_never_stops_a_book_from_being_read(tmp_path):
    blocker = tmp_path / "cache"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    path = make_docx(tmp_path / "a.docx", paragraph("text"))
    assert read_book(str(path), TextCache(str(blocker))).text == "text"


def test_pruning_forgets_only_the_files_that_are_gone(tmp_path):
    cache_dir = tmp_path / "cache"
    cache = TextCache(str(cache_dir))
    kept = make_docx(tmp_path / "kept.docx", paragraph("kept"))
    gone = make_docx(tmp_path / "gone.docx", paragraph("gone"))
    for path in (kept, gone):
        read_book(str(path), cache)
    (cache_dir / "leftover.tmp").write_text("x", encoding="utf-8")
    assert len(list(cache_dir.glob("*.json"))) == 2

    cache.prune({str(kept)})
    assert len(list(cache_dir.glob("*.json"))) == 1
    assert not (cache_dir / "leftover.tmp").exists()
    cache.prune(set())
    assert list(cache_dir.iterdir()) == []
    TextCache(str(tmp_path / "never-made")).prune(set())        # A cache that does not exist yet is fine.


# -- Scanning a folder ---------------------------------------------------------

def test_a_scan_reads_every_kind_of_book_in_a_stable_order_and_reports_what_it_could_not_read(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "b.txt").write_text("text book", encoding="utf-8")
    make_pdf(tmp_path / "a.pdf", "The text of a pdf book that has real words in it.")
    make_docx(tmp_path / "sub" / "c.docx", paragraph("word book"))
    make_scanned_pdf(tmp_path / "scan.pdf")
    (tmp_path / "broken.docx").write_bytes(b"nope")
    (tmp_path / "~$c.docx").write_bytes(b"owner file")
    (tmp_path / "notes.md").write_text("ignored", encoding="utf-8")

    scan = scan_book_files(str(tmp_path), str(tmp_path / "cache"))
    assert [os.path.relpath(book.path, tmp_path) for book in scan.books] == [
        "a.pdf", "b.txt", os.path.join("sub", "c.docx"),
    ]
    assert [(item.name, item.reason) for item in scan.unreadable] == [
        ("broken", Unreadable.DAMAGED), ("scan", Unreadable.NO_TEXT),
    ]
    assert scan.paths == {str(tmp_path / name) for name in ("a.pdf", "b.txt", "scan.pdf", "broken.docx")} | {
        str(tmp_path / "sub" / "c.docx")}


def test_a_scan_drops_the_cached_text_of_files_that_are_gone(tmp_path):
    books, cache = tmp_path / "books", tmp_path / "cache"
    books.mkdir()
    make_docx(books / "a.docx", paragraph("a"))
    make_docx(books / "b.docx", paragraph("b"))
    scan_book_files(str(books), str(cache))
    assert len(list(cache.glob("*.json"))) == 2
    (books / "b.docx").unlink()
    scan_book_files(str(books), str(cache))
    assert len(list(cache.glob("*.json"))) == 1


def test_load_book_files_keeps_giving_the_readable_books_only(tmp_path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    make_scanned_pdf(tmp_path / "scan.pdf")
    assert load_book_files(str(tmp_path)) == [BookFile(str(tmp_path / "a.txt"), "a")]
