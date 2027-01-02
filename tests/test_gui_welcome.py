# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The first-run welcome guide, driven through the real interface with a fake downloader."""

import os

import pytest

os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent"

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk
except (ValueError, ImportError):
    pytest.skip("GTK 4 / libadwaita are not installed", allow_module_level=True)

if not Gtk.init_check():
    pytest.skip("no display available", allow_module_level=True)

from gui_fakes import FakeDownloader
from gui_support import build_app, pump, start

from istinbat.core.catalog import EMBEDDER, LLMS, RERANKER
from istinbat.core.settings import Language, load_settings
from istinbat.gui.model_downloads import RowState
from istinbat.gui.welcome import WelcomeDialog


@pytest.fixture
def downloader():
    fake = FakeDownloader()
    yield fake
    fake.release.set()


@pytest.fixture
def make_app(tmp_path, downloader):
    created = []

    def factory(**options):
        options.setdefault("welcome", True)
        app, services, engine = build_app(tmp_path / f"run{len(created)}", downloader=downloader, **options)
        created.append((app, services))
        return app, services, engine

    yield factory

    for app, services in created:
        services.downloads.cancel()
        services.downloads.join(2)
        for window in list(app.get_windows()):
            window.destroy()
        services.worker.shutdown(timeout=1)
    Gtk.Widget.set_default_direction(Gtk.TextDirection.LTR)


def guide_of(window):
    dialog = window.get_visible_dialog()
    assert isinstance(dialog, WelcomeDialog), f"the visible dialog is {dialog!r}"
    return dialog


def choose_all_models(services, tmp_path):
    for attribute in ("embedder_model", "reranker_model", "llm_model"):
        path = tmp_path / attribute
        path.write_bytes(b"x")
        setattr(services.settings.paths, attribute, str(path))


def labels(dialog):
    return dialog._next.get_label(), dialog._back.get_visible()


def go_to_the_welcome_page(dialog):
    """The second page, after the disclaimer, which says what the app does."""
    dialog._next.emit("clicked")
    pump(0.2)


def go_to_the_finish_page(dialog):
    """The fourth page, which says what is ready and what is missing."""
    for _ in range(3):
        dialog._next.emit("clicked")
    pump(0.2)


def go_to_the_last_page(dialog):
    """The fifth page, with the buttons that lead on to the Library and Preferences."""
    for _ in range(4):
        dialog._next.emit("clicked")
    pump(0.2)


# -- when the guide opens --------------------------------------------------------------------------

def test_the_guide_opens_by_itself_on_the_first_start_without_models_and_loads_nothing(make_app):
    app, services, engine = make_app()
    window = start(app, services, load=False)
    pump(0.3)

    guide_of(window)
    assert engine.loads == 0 and services.engine is None


def test_the_guide_does_not_open_once_it_has_been_seen(make_app):
    app, services, _ = make_app(welcome=False)
    window = start(app, services, load=False)

    assert window.get_visible_dialog() is None


def test_an_installation_that_already_has_its_models_skips_the_guide_and_is_marked_done(make_app, tmp_path):
    app, services, _ = make_app()
    choose_all_models(services, tmp_path)
    window = start(app, services, load=False)

    assert window.get_visible_dialog() is None and services.settings.app.welcome_done


def test_the_main_menu_reopens_the_guide_whenever_the_user_wants_it(make_app):
    app, services, _ = make_app(welcome=False)
    window = start(app, services, load=False)

    app.activate_action("welcome-guide", None)
    pump(0.3)
    guide_of(window)


def test_closing_the_guide_is_remembered_in_the_settings_file(make_app, tmp_path):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    guide_of(window).close()
    pump(0.5)

    assert load_settings(tmp_path / "run0" / "settings.json").app.welcome_done


# -- the pages -------------------------------------------------------------------------------------

def test_the_guide_walks_through_five_pages_with_back_and_next(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))

    assert labels(dialog) == ("I Understand", False)               # The disclaimer comes first and has no Back.
    dialog._next.emit("clicked")
    assert dialog._index == 1 and labels(dialog) == ("Next", True)
    dialog._next.emit("clicked")
    assert dialog._index == 2 and labels(dialog) == ("Next", True)
    dialog._next.emit("clicked")
    assert dialog._index == 3 and labels(dialog) == ("Next", True)
    dialog._next.emit("clicked")
    assert dialog._index == 4 and labels(dialog) == ("Close", True)      # Models are missing, so it says Close.
    dialog._back.emit("clicked")
    assert dialog._index == 3
    dialog._back.emit("clicked")
    assert dialog._index == 2
    dialog._back.emit("clicked")
    dialog._back.emit("clicked")
    assert dialog._index == 0 and not dialog._back.get_visible()


def labels_under(widget):
    """Every label below ``widget``, in the order they are laid out."""
    found = []
    child = widget.get_first_child()
    while child is not None:
        if isinstance(child, Gtk.Label):
            found.append(child)
        found.extend(labels_under(child))
        child = child.get_next_sibling()
    return found


def test_the_guide_starts_with_the_disclaimer_and_all_of_its_sections(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))
    texts = [label.get_label() for label in labels_under(dialog._pages[0])]

    assert dialog._index == 0 and texts[0] == "Disclaimer and Terms of Use"
    headings = [label for label in labels_under(dialog._pages[0]) if "heading" in label.get_css_classes()]
    assert len(headings) == len(dialog._disclaimer_texts) == 11
    assert all(text.get_label().strip() for text in dialog._disclaimer_texts)


def test_the_disclaimer_covers_accuracy_advice_misuse_warranty_and_liability(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))
    everything = " ".join(label.get_label() for label in labels_under(dialog._pages[0]))

    for phrase in (
        "can be wrong", "fatwas", "not responsible for any unlawful", "“as is”", "at your own risk", "not liable",
        "Affero General Public License", "on your own computer",
    ):
        assert phrase in everything, phrase


def test_the_button_on_the_disclaimer_reads_i_understand_and_moves_on_to_the_welcome_page(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))

    assert dialog._next.get_label() == "I Understand"
    dialog._next.emit("clicked")
    assert dialog._index == 1 and dialog._next.get_label() == "Next"


def test_the_language_switch_sits_on_the_disclaimer_page_only(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))

    assert dialog._language.get_visible()
    go_to_the_welcome_page(dialog)
    assert not dialog._language.get_visible()
    dialog._back.emit("clicked")
    assert dialog._language.get_visible()


def test_the_disclaimer_is_in_arabic_when_the_language_is_arabic(make_app):
    app, services, _ = make_app()
    services.set_language(Language.AR)
    dialog = guide_of(start(app, services, load=False))
    texts = [label.get_label() for label in labels_under(dialog._pages[0])]

    assert texts[0] == "إخلاء المسؤولية وشروط الاستخدام"
    assert len(dialog._disclaimer_texts) == 11 and all(text.get_label().strip() for text in dialog._disclaimer_texts)
    assert not any(text.isascii() for text in texts)               # Every line is Arabic, none is left in English.


def test_opening_the_guide_again_from_the_menu_starts_at_the_disclaimer(make_app):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    guide_of(window).force_close()
    pump(0.4)

    app.activate_action("welcome-guide", None)
    pump(0.5)
    assert guide_of(window)._index == 0


def test_the_library_row_of_the_welcome_page_names_the_book_formats_and_karamtc_for_scans(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))

    subtitles = []
    stack = [dialog._pages[1]]                                     # The welcome page, after the disclaimer.
    while stack:
        widget = stack.pop()
        if isinstance(widget, Adw.ActionRow):
            subtitles.append(widget.get_subtitle())
        child = widget.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    assert any("PDF" in text and "Word" in text and "KaramTC" in text for text in subtitles)


def test_the_models_page_lists_the_same_rows_as_preferences_without_a_menu_around_them(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))
    group = dialog._downloads

    assert group.expander is None and group.get_title() == ""
    assert {EMBEDDER.key, RERANKER.key} <= set(group._rows) and all(option.key in group._rows for option in LLMS)
    assert all(row.state is RowState.DOWNLOAD for row in group._rows.values())
    assert services.settings.paths.models_dir in dialog._note.get_label()


def test_the_finish_page_says_which_models_are_missing(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))
    go_to_the_finish_page(dialog)

    assert dialog._finish.get_title() == "Almost there"
    text = dialog._finish.get_description()
    assert "an embedding model, a reranking model and a language model" in text


def test_the_finish_page_names_only_what_is_still_missing(make_app, tmp_path):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    path = tmp_path / "embedder"
    path.write_bytes(b"x")
    services.settings.paths.embedder_model = str(path)
    go_to_the_finish_page(dialog)

    text = dialog._finish.get_description()
    assert "an embedding model" not in text and "a reranking model and a language model" in text


def test_with_every_model_present_the_finish_page_says_all_set_and_the_last_page_offers_to_start(make_app, tmp_path):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    choose_all_models(services, tmp_path)
    go_to_the_finish_page(dialog)

    assert dialog._finish.get_title() == "You’re all set" and labels(dialog)[0] == "Next"
    go_to_the_last_page(dialog)
    assert labels(dialog)[0] == "Start Asking"
    dialog._next.emit("clicked")                                    # On the last page the button closes the guide.
    pump(0.5)
    assert window.get_visible_dialog() is None


# -- the last page: on to the library and the preferences -------------------------------------------

def test_the_last_page_leads_on_to_indexing_with_a_library_and_a_preferences_button(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))
    go_to_the_last_page(dialog)

    assert dialog._index == 4 and dialog._carousel.get_n_pages() == 5
    assert dialog._library_button.get_label() == "Open Library"
    assert dialog._preferences_button.get_label() == "Open Preferences"
    assert dialog._index_status.get_title() == "Index your books"
    assert "press Index" in dialog._index_status.get_description()


def test_the_library_button_closes_the_guide_and_opens_the_library(make_app, tmp_path):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    go_to_the_last_page(dialog)

    dialog._library_button.emit("clicked")
    pump(1.5, until=lambda: window._navigation.get_visible_page().get_tag() == "library")

    assert window._navigation.get_visible_page().get_tag() == "library"
    assert not isinstance(window.get_visible_dialog(), WelcomeDialog)
    assert load_settings(tmp_path / "run0" / "settings.json").app.welcome_done      # Leaving this way counts as done.


def test_the_preferences_button_closes_the_guide_and_opens_the_preferences(make_app):
    from istinbat.gui.preferences import PreferencesDialog

    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    go_to_the_last_page(dialog)

    dialog._preferences_button.emit("clicked")
    pump(1.5, until=lambda: isinstance(window.get_visible_dialog(), PreferencesDialog))

    assert isinstance(window.get_visible_dialog(), PreferencesDialog)
    assert window._navigation.get_visible_page().get_tag() == "chat"


def test_closing_from_the_last_page_with_its_own_button_opens_nothing_else(make_app):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    go_to_the_last_page(dialog)

    dialog._next.emit("clicked")
    pump(1.0)

    assert window.get_visible_dialog() is None and window._navigation.get_visible_page().get_tag() == "chat"


def test_the_last_page_is_translated_into_arabic(make_app):
    app, services, _ = make_app()
    services.set_language(Language.AR)
    dialog = guide_of(start(app, services, load=False))
    go_to_the_last_page(dialog)

    assert dialog._library_button.get_label() == "فتح المكتبة"
    assert dialog._preferences_button.get_label() == "فتح التفضيلات"
    assert dialog._index_status.get_title() == "افهرس كتبك"
    assert dialog._next.get_label() == "إغلاق"


# -- downloading from the guide --------------------------------------------------------------------

def download(window, dialog, key):
    """Press a row's Download button and accept the confirmation, which closes as it does for a real click."""
    dialog._downloads._rows[key]._download.emit("clicked")
    pump(0.2)
    confirmation = window.get_visible_dialog()
    confirmation.emit("response", "confirm")
    confirmation.force_close()
    pump(0.3)


def test_a_download_started_in_the_guide_shows_progress_and_is_selected_when_it_finishes(make_app, downloader):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    download(window, dialog, EMBEDDER.key)

    assert dialog._downloads._rows[EMBEDDER.key].state is RowState.DOWNLOADING
    downloader.release.set()
    services.downloads.join(5)
    pump(0.5)

    assert dialog._downloads._rows[EMBEDDER.key].state is RowState.IN_USE
    assert services.settings.paths.embedder_model.endswith(EMBEDDER.directory)


def test_closing_the_guide_does_not_stop_a_download_that_is_running(make_app, downloader):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    download(window, dialog, EMBEDDER.key)
    dialog.close()
    pump(0.5)

    assert services.downloads.active
    downloader.release.set()
    services.downloads.join(5)
    pump(0.3)
    assert services.settings.paths.embedder_model.endswith(EMBEDDER.directory)


def test_the_finish_page_mentions_a_download_that_carries_on_in_the_background(make_app, downloader):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    download(window, dialog, EMBEDDER.key)
    go_to_the_finish_page(dialog)

    assert "carries on in the background" in dialog._finish.get_description()


def test_how_a_download_ended_is_shown_inside_the_guide_where_the_user_is_looking(make_app, downloader):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    toasts = []
    dialog.add_toast = toasts.append
    download(window, dialog, EMBEDDER.key)
    downloader.release.set()
    services.downloads.join(5)
    pump(0.5)

    assert [toast.get_title() for toast in toasts] == ["Embedding model downloaded and selected."]


# -- the language switch on the first page ---------------------------------------------------------

def test_the_first_page_offers_a_language_switch_and_the_other_pages_do_not(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))

    assert dialog._language.get_visible() and dialog._language.get_label() == "العربية"
    assert dialog._language.get_action_name() == "app.toggle-language"
    dialog._next.emit("clicked")
    pump(0.2)
    assert not dialog._language.get_visible()
    dialog._back.emit("clicked")
    pump(0.2)
    assert dialog._language.get_visible()


def test_switching_the_language_in_the_guide_reopens_it_translated_on_the_new_window(make_app):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    assert dialog.get_title() == "Welcome"

    dialog._language.emit("clicked")
    pump(0.6)
    rebuilt = app.get_active_window()
    reopened = guide_of(rebuilt)

    assert rebuilt is not window and reopened is not dialog
    assert services.settings.app.language is Language.AR
    assert Gtk.Widget.get_default_direction() == Gtk.TextDirection.RTL
    assert reopened.get_title() == "مرحباً" and reopened._next.get_label() == "فهمت"
    assert reopened._language.get_label() == "English" and reopened._index == 0

    reopened._language.emit("clicked")
    pump(0.6)
    back = guide_of(app.get_active_window())
    assert back.get_title() == "Welcome" and services.settings.app.language is Language.EN
    assert Gtk.Widget.get_default_direction() == Gtk.TextDirection.LTR


def test_switching_the_language_does_not_count_as_having_read_the_guide(make_app, tmp_path):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))
    dialog._language.emit("clicked")
    pump(0.6)

    assert not services.settings.app.welcome_done
    assert not load_settings(tmp_path / "run0" / "settings.json").app.welcome_done
    guide_of(app.get_active_window()).close()
    pump(0.3)
    assert services.settings.app.welcome_done


def test_the_guide_that_was_replaced_leaves_no_subscription_behind(make_app):
    app, services, _ = make_app()
    dialog = guide_of(start(app, services, load=False))
    before = len(services.downloads._listeners)
    dialog._language.emit("clicked")
    pump(0.6)

    assert len(services.downloads._listeners) == before


def test_a_download_started_before_switching_the_language_is_still_shown_afterwards(make_app, downloader):
    app, services, _ = make_app()
    window = start(app, services, load=False)
    dialog = guide_of(window)
    dialog._next.emit("clicked")
    pump(0.2)
    download(window, dialog, EMBEDDER.key)
    dialog._back.emit("clicked")
    pump(0.2)
    dialog._language.emit("clicked")
    pump(0.6)

    reopened = guide_of(app.get_active_window())
    assert services.downloads.active
    assert reopened._downloads._rows[EMBEDDER.key].state is RowState.DOWNLOADING
    downloader.release.set()
    services.downloads.join(5)
    pump(0.5)
    assert reopened._downloads._rows[EMBEDDER.key].state is RowState.IN_USE


def test_the_language_cannot_change_from_the_guide_while_an_answer_is_running(make_app):
    app, services, _ = make_app(answer_delay=0.15)
    window = start(app, services)
    window._chat._entry.set_text("سؤال")
    window._chat._on_send_clicked()
    pump(0.1)
    assert window.is_busy
    app.activate_action("welcome-guide", None)
    pump(0.3)
    dialog = guide_of(window)
    toasts = []
    dialog.add_toast = toasts.append

    dialog._language.emit("clicked")
    pump(0.2)

    assert services.settings.app.language is Language.EN and app.get_active_window() is window
    assert guide_of(window) is dialog
    wait = "Wait for the current task to finish before changing the language."
    assert [toast.get_title() for toast in toasts] == [wait]
    pump(8, until=lambda: not window.is_busy)


def test_the_main_windows_own_language_button_still_works_with_the_guide_closed(make_app):
    app, services, _ = make_app(welcome=False)
    window = start(app, services, load=False)
    app.activate_action("toggle-language", None)
    pump(0.5)

    assert app.get_active_window() is not window and app.get_active_window().get_visible_dialog() is None


# -- Arabic ----------------------------------------------------------------------------------------

def test_the_guide_is_translated_into_arabic(make_app):
    app, services, _ = make_app()
    services.set_language(Language.AR)
    dialog = guide_of(start(app, services, load=False))

    assert dialog.get_title() == "مرحباً"
    assert dialog._next.get_label() == "فهمت"
    go_to_the_welcome_page(dialog)
    assert dialog._next.get_label() == "التالي"
    go_to_the_finish_page(dialog)
    assert dialog._finish.get_title() == "أوشكنا على الانتهاء" and "نموذج التضمين" in dialog._finish.get_description()
