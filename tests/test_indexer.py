# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

import os

import pytest
from book_files import make_docx, make_pdf, make_scanned_pdf, paragraph
from conftest import BOOK_A, BOOK_B, FakeCollection, FakeEmbedder

from istinbat.core import BookStatus, ProgressKey, index_library, rebuild_library, remove_book, scan_library
from istinbat.core.indexer import indexed_book_names
from istinbat.core.manifest import Manifest
from istinbat.core.readers import Unreadable


def run(settings, **overrides):
    overrides.setdefault("embedder", FakeEmbedder())
    overrides.setdefault("collection", FakeCollection())
    return index_library(settings, **overrides), overrides["collection"], overrides["embedder"]


def test_new_books_are_indexed_with_monotonic_progress(settings, write_book):
    path = write_book("a", BOOK_A)
    write_book("b", BOOK_B)
    updates = []
    report, collection, _ = run(settings, progress=updates.append)

    fractions = [update.fraction for update in updates]
    assert report.new_books == 2 and report.chunks_added == collection.count() > 0
    assert fractions == sorted(fractions) and fractions[-1] == 1.0
    assert updates[-1].key is ProgressKey.INDEX_DONE
    assert Manifest.load(settings.paths.manifest_file).digest_of(path)


def test_encoding_progress_carries_book_and_counts(settings, write_book):
    write_book("a", BOOK_A)
    updates = []
    run(settings, progress=updates.append)
    encoding = [u for u in updates if u.key is ProgressKey.INDEX_ENCODING]
    assert encoding and encoding[-1].args["book"] == "a"
    assert encoding[-1].args["done"] == encoding[-1].args["total"]


def test_second_run_does_nothing(settings, write_book):
    write_book("a", BOOK_A)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)
    calls = len(embedder.calls)

    report, _, _ = run(settings, collection=collection, embedder=embedder)
    assert report.nothing_to_do and report.unchanged_books == 1
    assert len(embedder.calls) == calls


def test_modified_book_replaces_only_its_own_chunks(settings, write_book):
    write_book("a", BOOK_A)
    write_book("b", BOOK_B)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)
    book_b_chunks = sum(1 for _, meta in collection.rows.values() if meta["source"] == "b")

    write_book("a", BOOK_A[:600] + " تعديل جديد في نص الكتاب كله هنا.")
    report, _, _ = run(settings, collection=collection, embedder=embedder)

    assert report.modified_books == 1
    sources = [meta["source"] for _, meta in collection.rows.values()]
    assert sources.count("b") == book_b_chunks
    assert all("رقم 39" not in doc for doc, meta in collection.rows.values() if meta["source"] == "a")


def test_removed_book_is_purged_and_manifest_saved(settings, write_book):
    path = write_book("a", BOOK_A)
    write_book("b", BOOK_B)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)

    os.remove(path)
    report, _, _ = run(settings, collection=collection, embedder=embedder)
    assert report.removed_books == 1
    assert {meta["source"] for _, meta in collection.rows.values()} == {"b"}
    assert Manifest.load(settings.paths.manifest_file).digest_of(path) is None


def test_cancel_keeps_only_finished_books(settings, write_book):
    write_book("a", BOOK_A)
    write_book("b", BOOK_B)
    embedder = FakeEmbedder()
    report, collection, _ = run(settings, embedder=embedder, cancel=lambda: len(embedder.calls) >= 1)

    manifest = Manifest.load(settings.paths.manifest_file)
    assert report.cancelled and len(manifest) == 1
    finished = os.path.splitext(os.path.basename(next(iter(manifest.known_paths()))))[0]
    assert {meta["source"] for _, meta in collection.rows.values()} == {finished}


def test_missing_books_folder_raises(settings):
    settings.paths.books_dir += "/missing"
    with pytest.raises(FileNotFoundError):
        index_library(settings, embedder=FakeEmbedder(), collection=FakeCollection())


def test_scan_library_reports_statuses(settings, write_book):
    write_book("a", BOOK_A)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)
    write_book("b", BOOK_B)
    write_book("a", BOOK_A + " إضافة جديدة في آخر الكتاب هنا.")

    statuses = {book.name: book.status for book in scan_library(settings)}
    assert statuses == {"a": BookStatus.MODIFIED, "b": BookStatus.NEW}


def test_changing_chunking_settings_marks_books_modified(settings, write_book):
    write_book("a", BOOK_A)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)
    assert {book.status for book in scan_library(settings)} == {BookStatus.INDEXED}

    settings.indexing.max_chunk_chars = 800
    assert {book.status for book in scan_library(settings)} == {BookStatus.MODIFIED}
    report, _, _ = run(settings, collection=collection, embedder=embedder)
    assert report.modified_books == 1


def test_rebuild_wipes_orphans_and_reindexes_everything(settings, write_book):
    write_book("a", BOOK_A)
    write_book("b", BOOK_B)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)
    original_ids, original_calls = set(collection.rows), len(embedder.calls)

    collection.upsert(["orphan"], [[0]], ["stale"], [{"source": "ghost", "norm_text": "x"}])
    report = rebuild_library(settings, embedder=embedder, collection=collection)

    assert "orphan" not in collection.rows
    assert set(collection.rows) == original_ids
    assert report.new_books == 2 and len(embedder.calls) > original_calls
    assert {book.status for book in scan_library(settings)} == {BookStatus.INDEXED}


# -- Removing a book ----------------------------------------------------------

def test_removing_a_book_drops_its_passages_and_manifest_entry_but_keeps_the_others(settings, write_book):
    path = write_book("a", BOOK_A)
    other = write_book("b", BOOK_B)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)

    assert remove_book(settings, path, collection=collection) is True

    assert {meta["source"] for _, meta in collection.rows.values()} == {"b"}
    manifest = Manifest.load(settings.paths.manifest_file)
    assert manifest.digest_of(path) is None and manifest.digest_of(other)
    assert indexed_book_names(settings) == ["b"]


def test_removing_a_book_leaves_its_file_which_then_shows_as_new_and_can_be_indexed_again(settings, write_book):
    path = write_book("a", BOOK_A)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)
    remove_book(settings, path, collection=collection)

    assert os.path.exists(path)
    assert {book.name: book.status for book in scan_library(settings)} == {"a": BookStatus.NEW}
    report, _, _ = run(settings, collection=collection, embedder=embedder)
    assert report.new_books == 1 and collection.count() > 0


def test_after_the_file_is_deleted_too_the_next_indexing_run_has_nothing_left_to_do(settings, write_book):
    path = write_book("a", BOOK_A)
    write_book("b", BOOK_B)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)

    remove_book(settings, path, collection=collection)
    os.remove(path)
    report, _, _ = run(settings, collection=collection, embedder=embedder)

    assert report.nothing_to_do and report.removed_books == 0


def test_removing_a_book_that_is_not_indexed_changes_nothing(settings, write_book):
    write_book("a", BOOK_A)
    write_book("b", BOOK_B)
    collection = FakeCollection()
    index_library(settings, embedder=FakeEmbedder(), collection=collection)
    added_later = write_book("c", BOOK_B)
    before = dict(collection.rows)

    assert remove_book(settings, added_later, collection=collection) is False
    assert collection.rows == before and len(Manifest.load(settings.paths.manifest_file)) == 2


def test_removing_a_book_forgets_a_namesake_in_another_folder_so_it_is_indexed_again(settings, write_book):
    first = write_book("a", BOOK_A)
    second = os.path.join(settings.paths.books_dir, "sub", "a.txt")
    os.makedirs(os.path.dirname(second))
    with open(second, "w", encoding="utf-8") as handle:
        handle.write(BOOK_B)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)

    remove_book(settings, first, collection=collection)

    assert collection.count() == 0                                  # The passages are stored under the shared name.
    assert len(Manifest.load(settings.paths.manifest_file)) == 0
    report, _, _ = run(settings, collection=collection, embedder=embedder)
    assert report.new_books == 2


def test_removing_a_book_does_not_touch_a_namesake_when_the_book_itself_was_not_indexed(settings, write_book):
    indexed = write_book("a", BOOK_A)
    collection = FakeCollection()
    index_library(settings, embedder=FakeEmbedder(), collection=collection)
    unindexed = os.path.join(settings.paths.books_dir, "sub", "a.txt")

    assert remove_book(settings, unindexed, collection=collection) is False
    assert collection.count() > 0 and Manifest.load(settings.paths.manifest_file).digest_of(indexed)


def test_removing_a_book_without_a_given_collection_opens_the_store_itself(settings, write_book, monkeypatch):
    path = write_book("a", BOOK_A)
    collection = FakeCollection()
    index_library(settings, embedder=FakeEmbedder(), collection=collection)
    monkeypatch.setattr("istinbat.core.indexer.open_collection", lambda _settings: collection)

    assert remove_book(settings, path) is True and collection.count() == 0


# -- PDF and Word books -------------------------------------------------------

def sources(collection):
    return sorted({meta["source"] for _, meta in collection.rows.values()})


def test_pdf_and_word_books_are_indexed_like_text_books(settings, write_book):
    books = settings.paths.books_dir
    write_book("plain", BOOK_A)
    make_pdf(os.path.join(books, "pdf-book.pdf"), "The library keeps many books about computers and data. " * 12)
    make_docx(os.path.join(books, "word-book.docx"), paragraph(BOOK_B))

    report, collection, _ = run(settings)

    assert report.new_books == 3 and report.unreadable_books == 0
    assert sources(collection) == ["pdf-book", "plain", "word-book"]
    assert indexed_book_names(settings) == ["pdf-book", "plain", "word-book"]
    again, _, _ = run(settings, collection=collection)
    assert again.nothing_to_do and again.unchanged_books == 3


def test_a_pdf_that_has_no_text_is_listed_and_left_out_of_indexing(settings, write_book):
    books = settings.paths.books_dir
    write_book("plain", BOOK_A)
    make_scanned_pdf(os.path.join(books, "scanned.pdf"))

    infos = {info.name: info for info in scan_library(settings)}
    assert infos["scanned"].status is BookStatus.UNREADABLE
    assert infos["scanned"].problem is Unreadable.NO_TEXT and infos["scanned"].characters == 0
    assert infos["plain"].status is BookStatus.NEW and infos["plain"].problem is None

    report, collection, _ = run(settings)
    assert report.new_books == 1 and report.unreadable_books == 1
    assert sources(collection) == ["plain"]
    assert not report.nothing_to_do                                  # The text book was new.
    assert run(settings, collection=collection)[0].nothing_to_do


def test_a_book_that_stops_being_readable_keeps_what_the_index_holds_of_it(settings):
    path = os.path.join(settings.paths.books_dir, "book.docx")
    make_docx(path, paragraph(BOOK_A))
    collection = FakeCollection()
    run(settings, collection=collection)
    held = dict(collection.rows)

    with open(path, "wb") as handle:               # Cut off while it is being copied, say.
        handle.write(b"PK")
    report, _, _ = run(settings, collection=collection)

    assert report.unreadable_books == 1 and report.removed_books == 0 and report.nothing_to_do
    assert collection.rows == held and Manifest.load(settings.paths.manifest_file).digest_of(path)
    assert [info.status for info in scan_library(settings)] == [BookStatus.UNREADABLE]


def test_a_pdf_and_a_text_file_of_the_same_book_both_stay_indexed_when_one_of_them_changes(settings, write_book):
    books = settings.paths.books_dir
    write_book("book", BOOK_A)
    pdf = os.path.join(books, "book.pdf")
    make_pdf(pdf, "Another text of the same book, kept as a pdf file. " * 10)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)
    both = dict(collection.rows)
    assert len(both) > 1 and sources(collection) == ["book"]

    write_book("book", BOOK_B)                                       # Only the text file changes.
    report, _, _ = run(settings, collection=collection, embedder=embedder)

    assert report.modified_books == 2 and report.unchanged_books == 0       # The pdf is indexed again with it.
    pdf_rows = {key for key, (document, _) in both.items() if "same book" in document}
    assert pdf_rows and pdf_rows <= set(collection.rows)            # Its passages are still there ...
    assert any("نتائج معالجة" in document for document, _ in collection.rows.values())      # ... beside the new ones.
    assert not any("الحاسوب جهاز" in document for document, _ in collection.rows.values())  # The old ones are gone.
    assert run(settings, collection=collection, embedder=embedder)[0].nothing_to_do


def test_deleting_one_of_two_books_with_the_same_name_indexes_the_other_again(settings, write_book):
    books = settings.paths.books_dir
    text = write_book("book", BOOK_A)
    pdf = os.path.join(books, "book.pdf")
    make_pdf(pdf, "A text that only the pdf file has, long enough to be indexed. " * 10)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)

    os.remove(pdf)
    report, _, _ = run(settings, collection=collection, embedder=embedder)

    assert report.removed_books == 1 and report.new_books == 1                # The text file comes back as new.
    assert collection.count() > 0 and sources(collection) == ["book"]
    assert not any("only the pdf" in document for document, _ in collection.rows.values())
    assert Manifest.load(settings.paths.manifest_file).known_paths() == {text}


def test_a_changed_book_that_shares_its_name_with_a_new_one_does_not_lose_the_new_ones_passages(settings, write_book):
    write_book("book", BOOK_A)
    collection, embedder = FakeCollection(), FakeEmbedder()
    run(settings, collection=collection, embedder=embedder)

    write_book("book", BOOK_B)
    make_docx(os.path.join(settings.paths.books_dir, "book.docx"), paragraph("A word file of the same name. " * 20))
    run(settings, collection=collection, embedder=embedder)

    texts = " ".join(document for document, _ in collection.rows.values())
    assert "نتائج معالجة" in texts and "word file of the same name" in texts


# -- Nothing to index means no model is loaded ---------------------------------

def test_there_is_no_work_without_books_and_no_embedder_is_loaded_for_it(settings, monkeypatch):
    def forbidden(_settings):
        raise AssertionError("no model should be loaded when there is nothing to index")

    monkeypatch.setattr("istinbat.core.indexer.load_embedder", forbidden)
    collection = FakeCollection()
    report = index_library(settings, collection=collection)
    assert report.nothing_to_do and collection.count() == 0


def test_a_folder_of_unreadable_books_needs_no_embedder_either(settings, monkeypatch):
    monkeypatch.setattr("istinbat.core.indexer.load_embedder", lambda _s: pytest.fail("a model was loaded"))
    make_scanned_pdf(os.path.join(settings.paths.books_dir, "scan.pdf"))
    report = index_library(settings, collection=FakeCollection())
    assert report.nothing_to_do and report.unreadable_books == 1
