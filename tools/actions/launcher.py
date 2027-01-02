# SPDX-License-Identifier: GPL-3.0-or-later
"""Opens Android apps that were asked for while Android is off or starting.

Every app asked for gets its own process, with its own window under the app's
name and icon, like any app that is still loading. All of them line up for one
D-Bus name, so they open one at a time, in the order they were asked for.
"""

import configparser
import logging
import os
import shutil
import signal
import subprocess
import sys
import time

import dbus
from gi.repository import Gio, GLib

import tools.config
import tools.helpers.ipc

TURN_NAME = "io.furios.Andromeda.Launcher"
SESSION_NAME = "io.furios.Andromeda.Session"
READY_PROP = "furios.android.userunlocked"
POLL_MS = 500
TIMEOUT_SEC = 180
# Start Android again if it still isn't running after this long.
RESTART_SEC = 10
# The app's own window needs a moment after Android is told to open it.
LINGER_MS = 1500
SCHEMA = "io.github.neathwel.andromeda"
ASK_KEY = "ask-before-start"

def session_running():
    return bool(dbus.SessionBus().name_has_owner(SESSION_NAME))

def others_waiting():
    return bool(dbus.SessionBus().name_has_owner(TURN_NAME))

def ask_setting():
    if Gio.SettingsSchemaSource.get_default().lookup(SCHEMA, True):
        return Gio.Settings.new(SCHEMA)
    return None

def should_ask():
    """A tap on an app can be a slip, and starting Android takes a while."""
    settings = ask_setting()
    return not session_running() and (settings is None or settings.get_boolean(ASK_KEY))

def dont_ask_again():
    settings = ask_setting()
    if settings:
        settings.set_boolean(ASK_KEY, False)
        Gio.Settings.sync()

def is_ready():
    """True when Android has started far enough to open apps."""
    try:
        if not session_running():
            return False
        container = tools.helpers.ipc.DBusContainerService()
        container.Unfreeze(timeout=5)
        return str(container.Getprop(READY_PROP, timeout=5)).strip().lower() == "true"
    except dbus.DBusException:
        return False

def describe(package):
    """Window id, name and icon, as in the app's own desktop file."""
    if not package or "/" in package:
        return "Andromeda", "Android", "andromeda"
    app_id = f"android.{package}"
    path = os.path.join(tools.config.session_defaults["xdg_data_home"],
                        "applications", app_id + ".desktop")
    entry = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        entry.read(path, encoding="utf-8")
        section = entry["Desktop Entry"]
        return app_id, section.get("Name", package), section.get("Icon", "andromeda")
    except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
        return app_id, package, "andromeda"

def start_android():
    """Start the session outside this app's scope, so it outlives the window."""
    command = [os.path.abspath(sys.argv[0]), "session", "start"]
    if shutil.which("systemd-run"):
        wrapper = ["systemd-run", "--user", "--collect", "--quiet",
                   "--unit=andromeda-session-on-demand"]
        for key in ("WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "XDG_DATA_HOME", "GRID_UNIT_PX"):
            if os.environ.get(key):
                wrapper.append(f"--setenv={key}={os.environ[key]}")
        if subprocess.run(wrapper + command, check=False).returncode == 0:
            return
        if session_running():
            return
    subprocess.Popen(command, start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

class Notice:
    """The "Android is starting" notification."""

    def __init__(self, text):
        self.id = None
        try:
            self.service = dbus.Interface(
                dbus.SessionBus().get_object("org.freedesktop.Notifications",
                                             "/org/freedesktop/Notifications"),
                "org.freedesktop.Notifications")
            hints = dbus.Dictionary({"transient": True, "desktop-entry": "Andromeda"},
                                    signature="sv")
            self.id = self.service.Notify(
                "Android", 0, "andromeda", "Android is starting",
                text,
                dbus.Array([], signature="s"), hints, TIMEOUT_SEC * 1000, timeout=3)
        except dbus.DBusException as error:
            logging.info(f"No notification: {error}")

    def close(self):
        if self.id is not None:
            try:
                self.service.CloseNotification(self.id, timeout=3)
            except dbus.DBusException:
                pass
            self.id = None

class Launch:
    """One app waiting for Android and for its turn."""

    def __init__(self, open_app, notice="Your apps will open when it's ready.", begin=True):
        self.open_app = open_app
        self.notice_text = notice
        self.on_failed = lambda: None
        self.on_done = lambda: None
        self.notice = None
        self.asking = False
        self.finished = False
        self.opened = False
        self.bus = dbus.SessionBus()
        for number in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number, self.terminated)
        self.begun = self.failed = False
        if begin:
            self.begin()

    def begin(self):
        self.begun = True
        self.failed = False
        self.deadline = time.monotonic() + TIMEOUT_SEC
        self.next_start = 0
        # Queued behind the apps asked for earlier. Released in give_up_turn() or on exit.
        self.bus.request_name(TURN_NAME, 0)
        self.wake_android()
        GLib.timeout_add(POLL_MS, self.poll)

    def my_turn(self):
        return self.bus.get_name_owner(TURN_NAME) == self.bus.get_unique_name()

    def wake_android(self):
        """Start Android if it's off. It can also stop again, or fail to start."""
        if not self.my_turn() or session_running() or time.monotonic() < self.next_start:
            return
        self.next_start = time.monotonic() + RESTART_SEC
        if not self.notice:
            self.notice = Notice(self.notice_text)
        start_android()

    def close_notice(self):
        if self.notice:
            self.notice.close()
            self.notice = None

    def give_up_turn(self):
        self.close_notice()
        self.bus.release_name(TURN_NAME)

    def terminated(self):
        self.stop()
        sys.exit(0)

    def stop(self):
        if not self.finished:
            self.finished = True
            self.give_up_turn()
            self.on_done()

    def poll(self):
        if self.finished:
            return False
        if time.monotonic() > self.deadline:
            self.failed = True
            self.give_up_turn()
            self.on_failed()
            return False
        if not self.asking and self.my_turn():
            self.wake_android()
            self.ask()
        return True

    def ask(self):
        """Ask without blocking: the container service is busy while starting."""
        def answered(value):
            self.asking = False
            if not self.finished and str(value).strip().lower() == "true":
                self.open()

        def not_yet(_error):
            self.asking = False

        def unfrozen():
            container.Getprop(READY_PROP, reply_handler=answered,
                              error_handler=not_yet, timeout=15)

        if not session_running():
            return
        self.asking = True
        try:
            container = tools.helpers.ipc.DBusContainerService()
            # Android can be frozen part way through starting.
            container.Unfreeze(reply_handler=unfrozen, error_handler=not_yet, timeout=15)
        except dbus.DBusException as error:
            not_yet(error)

    def open(self):
        self.deadline = float("inf")
        self.asking = True
        self.opened = True
        self.close_notice()
        self.open_app()
        GLib.timeout_add(LINGER_MS, self.stop)

def run(open_app, package):
    ask = should_ask()
    launch = Launch(open_app, begin=not ask)
    try:
        from tools.helpers import starting_window
        starting_window.show(launch, *describe(package),
                             dont_ask_again=dont_ask_again if ask else None)
    except (ImportError, ValueError, RuntimeError) as error:
        logging.info(f"No window while Android starts: {error}")
        if not launch.begun:
            launch.begin()
        loop = GLib.MainLoop()
        launch.on_done = launch.on_failed = loop.quit
        loop.run()
        if launch.failed:
            logging.error("Android did not start in time")
