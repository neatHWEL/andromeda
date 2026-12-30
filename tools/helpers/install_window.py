# SPDX-License-Identifier: GPL-3.0-or-later
"""The window that opens when an APK is tapped in the file manager."""

import os
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from tools.actions import installer
from tools.helpers import apk

def show(path):
    if not Gtk.init_check():
        raise RuntimeError("no display")
    GLib.set_prgname("andromeda.app.install")
    app = Adw.Application(flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", lambda _app: Window(app, path).present())
    app.run([])

class Window(Adw.ApplicationWindow):
    def __init__(self, app, path):
        super().__init__(application=app, title="Install App",
                         default_width=360, default_height=640)
        self.path = path
        self.info = None
        self.job = None

        centred = {"wrap": True, "justify": Gtk.Justification.CENTER}
        self.icon = Gtk.Image(icon_name="andromeda", pixel_size=96)
        self.name = Gtk.Label(css_classes=["title-2"], **centred)
        self.details = Gtk.Label(css_classes=["dim-label"], **centred)
        self.spinner = Gtk.Spinner(width_request=32, height_request=32)
        self.message = Gtk.Label(**centred)
        self.primary = Gtk.Button(css_classes=["pill", "suggested-action"],
                                  halign=Gtk.Align.CENTER)
        self.secondary = Gtk.Button(css_classes=["pill"], halign=Gtk.Align.CENTER)
        self.primary.connect("clicked", lambda _button: self.on_primary())
        self.secondary.connect("clicked", lambda _button: self.close())
        self.connect("close-request", self.on_close)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, vexpand=True,
                      valign=Gtk.Align.CENTER, margin_start=24, margin_end=24)
        for widget in (self.icon, self.name, self.details, self.spinner, self.message,
                       self.primary, self.secondary):
            box.append(widget)
        self.set_content(box)

        self.name.set_label(os.path.basename(path))
        self.state(busy=True, secondary="Cancel")
        threading.Thread(target=self.read, daemon=True).start()

    def state(self, message="", busy=False, primary=None, action=None, secondary=None):
        self.message.set_label(message)
        self.message.set_visible(bool(message))
        self.spinner.set_visible(busy)
        self.spinner.set_spinning(busy)
        self.on_primary = action
        for button, label in ((self.primary, primary), (self.secondary, secondary)):
            button.set_visible(bool(label))
            button.set_label(label or "")

    def read(self):
        languages = [name.replace("_", "-") for name in GLib.get_language_names()]
        try:
            info = apk.read(self.path, languages)
            info["size"] = os.path.getsize(self.path)
        except (apk.NotAnApk, OSError):
            info = None
        GLib.idle_add(self.ask, info)

    def ask(self, info):
        if info is None:
            self.state("This file isn't an Android app, or it's damaged.", secondary="Close")
            return
        self.info = info
        self.name.set_label(info["name"])
        self.details.set_label("\n".join(filter(None, (
            f"Version {info['version']}" if info["version"] else "",
            GLib.format_size(info["size"]), info["package"]))))
        if info["icon"]:
            try:
                self.icon.set_from_paintable(
                    Gdk.Texture.new_from_bytes(GLib.Bytes.new(info["icon"])))
            except GLib.Error:
                pass
        update = installer.is_installed(info["package"])
        self.state("Update this app?" if update else "Install this app?",
                   primary="Update" if update else "Install", action=self.install,
                   secondary="Cancel")

    def install(self):
        self.state("Getting Android ready…", busy=True, secondary="Cancel")
        self.job = installer.Installer(
            self.path, lambda: self.state("Installing…", busy=True), self.result)

    def result(self, reason):
        self.job = None
        if reason:
            self.state(reason, primary="Try Again", action=self.install, secondary="Close")
        else:
            self.state("Installed", primary="Open", action=self.open, secondary="Done")

    def open(self):
        installer.open_app(self.info["package"])
        self.close()

    def on_close(self, _window):
        if self.job:
            if self.job.launch.opened:
                # Android has the file. Wait for the answer, then tidy up.
                self.job.on_result = lambda _reason: self.get_application().quit()
                self.set_visible(False)
                return True
            self.job.cancel()
        return False
