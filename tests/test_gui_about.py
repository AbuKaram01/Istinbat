# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The About dialog and the main-menu entry that opens it, driven through the real interface."""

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

from gui_support import build_app, pump, start

from istinbat.gui.widgets import window_buttons


@pytest.fixture
def running_app(tmp_path):
    app, services, _engine = build_app(tmp_path / "run")
    window = start(app, services, load=False)
    yield app, services, window
    for open_window in list(app.get_windows()):
        open_window.destroy()
    services.worker.shutdown(timeout=1)
    Gtk.Widget.set_default_direction(Gtk.TextDirection.LTR)


def test_the_main_menu_calls_the_about_entry_just_about(running_app):
    _app, services, _window = running_app
    _language, menu_button = window_buttons(services.translate)
    model = menu_button.get_menu_model()

    labels = [model.get_item_attribute_value(i, "label", None).get_string() for i in range(model.get_n_items())]
    assert labels == ["Library", "Preferences", "Welcome Guide", "About", "Quit"]


def test_the_about_dialog_has_every_field_the_other_programs_fill_in(running_app):
    app, _services, window = running_app

    app.activate_action("about", None)
    pump(0.3)

    about = window.get_visible_dialog()
    assert isinstance(about, Adw.AboutDialog)
    assert about.get_application_name() == "Istinbat"
    assert about.get_developer_name() == "AbuKaram01"
    assert about.get_developers() == ["AbuKaram01"]
    assert about.get_copyright() == "© 2026 AbuKaram01"
    assert about.get_website() == "https://github.com/AbuKaram01/istinbat"
    assert about.get_issue_url() == "https://github.com/AbuKaram01/istinbat/issues"
    assert about.get_license_type() == Gtk.License.AGPL_3_0
    assert about.get_comments()
