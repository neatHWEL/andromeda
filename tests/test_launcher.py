# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs the real launcher against a fake Android on a private D-Bus.

xvfb-run -a dbus-run-session -- python3 tests/test_launcher.py
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOT = 2.5

# Plays the container service, the session, and the launches the queue makes.
FAKE = r'''#!/usr/bin/env python3
import os, sys, time
sys.path.append(ROOT_PATH)
log = open(os.environ["TEST_LOG"], "a", buffering=1)
args = sys.argv[1:]
import dbus, dbus.service, dbus.mainloop.glib
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
from gi.repository import GLib
if args == ["session", "start"]:
    log.write("session start\n")
    marker = os.environ["TEST_LOG"] + ".died"
    if os.environ.get("TEST_FIRST_START_DIES") and not os.path.exists(marker):
        open(marker, "w").close()
        sys.exit(1)
    began = time.monotonic()
    session = dbus.service.BusName("io.furios.Andromeda.Session", dbus.SessionBus())
    container = dbus.service.BusName("io.furios.Andromeda.Container", dbus.SystemBus())
    IFACE = "io.furios.Andromeda.ContainerManager"
    class Container(dbus.service.Object):
        @dbus.service.method(IFACE, in_signature="", out_signature="")
        def Unfreeze(self):
            pass
        @dbus.service.method(IFACE, in_signature="s", out_signature="s")
        def Getprop(self, name):
            if time.monotonic() - began < BOOT_TIME:
                raise RuntimeError("container is starting")
            return "true"
    Container(container, "/ContainerManager")
    GLib.timeout_add_seconds(25, lambda: os._exit(0))
    GLib.MainLoop().run()
else:
    # gbinder exists only on the phone, and isn't used here.
    from unittest import mock
    sys.modules["gbinder"] = mock.MagicMock()
    from tools.actions import app_manager, launcher
    def opened():
        busy = dbus.SessionBus().name_has_owner(launcher.TURN_NAME)
        log.write(("queued " if busy else "direct ") + args[-1] + "\n")
    app_manager.maybeLaunchLater(opened, args[-1])
'''

SERVER = '''
import os
import dbus, dbus.service, dbus.mainloop.glib
from gi.repository import GLib
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
NAME = "org.freedesktop.Notifications"
notes = open(os.environ["TEST_LOG"] + ".notes", "a", buffering=1)
class Server(dbus.service.Object):
    @dbus.service.method(NAME, in_signature="susssasa{sv}i", out_signature="u")
    def Notify(self, app, replaces, icon, title, text, actions, hints, expire):
        notes.write("open\\n")
        return 1
    @dbus.service.method(NAME, in_signature="u", out_signature="")
    def CloseNotification(self, _id):
        notes.write("close\\n")
name = dbus.service.BusName(NAME, dbus.SessionBus())
Server(name, "/org/freedesktop/Notifications")
GLib.MainLoop().run()
'''

class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / "log"
        self.log.touch()
        self.cli = Path(self.tmp.name) / "andromeda"
        self.cli.write_text(FAKE.replace("ROOT_PATH", repr(str(ROOT)))
                            .replace("BOOT_TIME", str(BOOT)))
        self.cli.chmod(0o755)
        # No systemd in the test: a failing systemd-run makes it use the fallback.
        systemd_run = Path(self.tmp.name) / "systemd-run"
        systemd_run.write_text("#!/bin/sh\nexit 1\n")
        systemd_run.chmod(0o755)
        self.env = dict(os.environ, TEST_LOG=str(self.log), PATH=self.tmp.name + ":/usr/bin",
                        DBUS_SYSTEM_BUS_ADDRESS=os.environ["DBUS_SESSION_BUS_ADDRESS"],
                        PYTHONDONTWRITEBYTECODE="1", GTK_A11Y="none")
        self.addCleanup(subprocess.run, ["pkill", "-f", str(self.cli)], check=False)

    def tap(self, *args, **env):
        return subprocess.Popen([str(self.cli), "app", *args], env=dict(self.env, **env))

    def lines(self):
        return self.log.read_text().splitlines()

    def test_each_app_waits_and_opens_in_order(self):
        waiting = []
        for package in ("org.one", "org.two", "org.three"):
            waiting.append(self.tap("launch", package))
            time.sleep(0.8)
        self.assertEqual([p.poll() for p in waiting], [None] * 3, "each app keeps its own window")
        for process in waiting:
            self.assertEqual(process.wait(12), 0)
        self.assertEqual(self.lines(), ["session start", "queued org.one", "queued org.two",
                                        "queued org.three"])
        # Android is on now: no window, no waiting.
        self.assertEqual(self.tap("launch", "org.four").wait(10), 0)
        self.assertEqual(self.lines()[-1], "direct org.four")

    def test_closing_the_first_app_leaves_the_others(self):
        first = self.tap("launch", "org.one")
        time.sleep(0.8)
        second = self.tap("launch", "org.two")
        time.sleep(0.8)
        first.terminate()
        first.wait(5)
        self.assertEqual(second.wait(12), 0)
        self.assertEqual(self.lines(), ["session start", "queued org.two"])

    def test_a_failed_start_is_repeated(self):
        first = self.tap("launch", "org.one", TEST_FIRST_START_DIES="1")
        time.sleep(0.8)
        second = self.tap("launch", "org.two")
        self.assertEqual(first.wait(25), 0)
        self.assertEqual(second.wait(10), 0)
        self.assertEqual(self.lines(), ["session start", "session start",
                                        "queued org.one", "queued org.two"])

    def test_the_notification_goes_away(self):
        server = subprocess.Popen([sys.executable, "-c", SERVER], env=self.env)
        time.sleep(1)
        killed = self.tap("launch", "org.one")
        time.sleep(1.2)
        killed.terminate()
        killed.wait(5)
        self.assertEqual(self.tap("launch", "org.two").wait(15), 0)
        time.sleep(0.5)
        server.terminate()
        server.wait()
        said = Path(str(self.log) + ".notes").read_text().split()
        self.assertEqual(said[:2], ["open", "close"])
        self.assertEqual(said.count("open"), said.count("close"))

if __name__ == "__main__":
    unittest.main()
