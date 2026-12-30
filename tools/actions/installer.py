# SPDX-License-Identifier: GPL-3.0-or-later
"""Asks before installing an APK, then installs it and says how it went."""

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile

import dbus

import tools.config
import tools.helpers.ipc
from tools.actions import launcher

INSTALL_TIMEOUT_SEC = 600

REASONS = {
    "INSTALL_FAILED_UPDATE_INCOMPATIBLE":
        "The installed version comes from a different source. Remove it first.",
    "INSTALL_FAILED_VERSION_DOWNGRADE": "A newer version is already installed.",
    "INSTALL_FAILED_INSUFFICIENT_STORAGE": "There isn't enough space.",
    "INSTALL_FAILED_NO_MATCHING_ABIS": "This app isn't made for this phone's processor.",
    "INSTALL_FAILED_OLDER_SDK": "This app needs a newer Android version.",
    "INSTALL_FAILED_MISSING_SPLIT": "This is only one part of an app. Install it from a store.",
    "INSTALL_FAILED_INVALID_APK": "This is only one part of an app, or it's damaged.",
    "INSTALL_PARSE_FAILED_NO_CERTIFICATES": "The file isn't signed, or it's damaged.",
}

def explain(output):
    """None if Android installed it, otherwise a reason to show."""
    if re.search(r"^Success\b", output, re.M):
        return None
    code = re.search(r"INSTALL_[A-Z_]+", output)
    if code:
        return REASONS.get(code[0], f"Android said: {code[0]}")
    return "Android didn't accept the file."

def is_installed(package):
    return os.path.exists(os.path.join(tools.config.session_defaults["xdg_data_home"],
                                       "applications", f"android.{package}.desktop"))

class Installer:
    """Installs one file. Starts Android first if it's off."""

    def __init__(self, path, on_installing, on_result):
        self.path = path
        self.on_installing = on_installing
        self.on_result = on_result
        self.launch = launcher.Launch(self.install, "The app will install when it's ready.")
        self.launch.on_failed = lambda: on_result("Android didn't start.")

    def cancel(self):
        """Only works until Android has been given the file."""
        self.launch.stop()

    def install(self):
        self.on_installing()
        folder = os.path.join(tools.config.session_defaults["andromeda_data"], "waydroid_tmp")
        try:
            os.makedirs(folder, exist_ok=True)
            handle, copy = tempfile.mkstemp(suffix=".apk", dir=folder)
            os.close(handle)
        except OSError as error:
            self.on_result(f"Couldn't copy the file: {error.strerror}")
            return

        def finish(reason):
            try:
                os.remove(copy)
            except OSError:
                pass
            self.on_result(reason)

        def failed(error):
            logging.error(f"Install failed: {error}")
            finish("Andromeda didn't answer.")

        try:
            shutil.copyfile(self.path, copy)
            os.chmod(copy, 0o644)
            tools.helpers.ipc.DBusContainerService().InstallApk(
                os.path.basename(copy), timeout=INSTALL_TIMEOUT_SEC,
                reply_handler=lambda output: finish(explain(str(output))),
                error_handler=failed)
        except OSError as error:
            finish(f"Couldn't copy the file: {error.strerror}")
        except dbus.DBusException as error:
            failed(error)

def open_app(package):
    subprocess.Popen([os.path.abspath(sys.argv[0]), "app", "launch", package],
                     start_new_session=True, stdin=subprocess.DEVNULL)

def ask(path):
    from tools.helpers import install_window
    install_window.show(path)
