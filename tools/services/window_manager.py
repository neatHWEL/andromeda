# SPDX-License-Identifier: GPL-3.0-or-later
"""Closes the windows of Android apps that have ended by themselves."""

import logging
import subprocess
import threading

import dbus

receiver = None

def wlrctl(*command):
    return subprocess.run(["wlrctl", "toplevel", *command], stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=5, check=False).returncode == 0

def close(package, front):
    try:
        window = f"app_id:android.{package}"
        had_focus = wlrctl("find", window, "state:focused")
        wlrctl("close", window)
        if had_focus and front:
            wlrctl("focus", f"app_id:android.{front}")
    except (OSError, subprocess.TimeoutExpired) as error:
        logging.error(f"Couldn't close the window of {package}: {error}")

def start(args):
    global receiver

    def app_closed(package, front):
        threading.Thread(target=close, args=(str(package), str(front)), daemon=True).start()

    receiver = dbus.SystemBus().add_signal_receiver(
        app_closed, signal_name="AppClosed",
        dbus_interface="io.furios.Andromeda.ContainerManager",
        bus_name="io.furios.Andromeda.Container")

def stop(args):
    global receiver
    if receiver:
        receiver.remove()
        receiver = None
