# SPDX-License-Identifier: GPL-3.0-or-later
"""An app's window while Android starts: its icon, its name and a spinner.

With dont_ask_again it first asks whether to start Android. That is called when
the user doesn't want the question any more.
"""

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

def show(launch, app_id, name, icon_name, dont_ask_again=None):
    if not Gtk.init_check():
        raise RuntimeError("no display")

    # The program name becomes the window's app id, which is the one Android's
    # own window for this app uses, so the shell shows the app's name and icon.
    # Application(application_id=...) won't do: not every package name is valid.
    GLib.set_prgname(app_id)
    app = Adw.Application(flags=Gio.ApplicationFlags.NON_UNIQUE)

    def activate(_app):
        icon = Gtk.Image(pixel_size=96)
        if icon_name.startswith("/") and GLib.file_test(icon_name, GLib.FileTest.EXISTS):
            icon.set_from_file(icon_name)
        else:
            icon.set_from_icon_name("andromeda")
        title = Gtk.Label(label=name, wrap=True, justify=Gtk.Justification.CENTER,
                          css_classes=["title-2"])
        spinner = Gtk.Spinner(spinning=True, width_request=32, height_request=32)
        failed = Gtk.Label(label="Android didn't start.", visible=False, wrap=True,
                           justify=Gtk.Justification.CENTER, css_classes=["dim-label"])
        retry = Gtk.Button(label="Try Again", visible=False, halign=Gtk.Align.CENTER,
                           css_classes=["pill", "suggested-action"])

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, valign=Gtk.Align.CENTER,
                      vexpand=True, margin_start=24, margin_end=24)
        question = Gtk.Label(label="Android is off. Start it to open this app?", wrap=True,
                             justify=Gtk.Justification.CENTER)
        start = Gtk.Button(label="Start Android", css_classes=["pill", "suggested-action"])
        cancel = Gtk.Button(label="Cancel", css_classes=["pill"])
        remember = Gtk.CheckButton(label="Don't ask again", halign=Gtk.Align.CENTER)
        asking = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                         halign=Gtk.Align.CENTER)
        for widget in (question, remember, start, cancel):
            asking.append(widget)
        remember.set_margin_bottom(12)
        asking.set_visible(dont_ask_again is not None)
        spinner.set_visible(dont_ask_again is None)

        for widget in (icon, title, asking, spinner, failed, retry):
            box.append(widget)
        window = Adw.ApplicationWindow(application=app, title=name, content=box,
                                       default_width=360, default_height=640)

        def show_failed(is_failed):
            spinner.set_visible(not is_failed)
            failed.set_visible(is_failed)
            retry.set_visible(is_failed)

        def try_again(_button):
            show_failed(False)
            launch.begin()

        def start_now(_button):
            if remember.get_active():
                dont_ask_again()
            asking.set_visible(False)
            show_failed(False)
            launch.begin()

        def key_pressed(_controller, key, _code, _state):
            # The phone's Back button
            if key in (Gdk.KEY_Escape, Gdk.KEY_Back):
                window.close()
                return True
            return False

        def closed(_window):
            # Closing the window means: don't open this app after all.
            launch.stop()
            return False

        launch.on_failed = lambda: show_failed(True)
        launch.on_done = app.quit
        retry.connect("clicked", try_again)
        start.connect("clicked", start_now)
        cancel.connect("clicked", lambda _button: window.close())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", key_pressed)
        window.add_controller(keys)
        window.connect("close-request", closed)
        window.present()

    app.connect("activate", activate)
    app.run([])
