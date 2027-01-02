# SPDX-License-Identifier: GPL-3.0-or-later
"""Hides Android's own Back button while the phone's shell has one.

The phone says so in a setting of the home screen (phosh-home-launcher). The
button comes back when the user goes back to swiping.
"""
import logging

import dbus
from gi.repository import Gio

from tools.helpers import ipc

SCHEMA = "io.github.neathwel.home"
settings = None


def apply():
    """Also called when Android is ready."""
    if settings is None:
        return
    try:
        ipc.DBusContainerService().HideNavigationBar(settings.get_string("navigation") == "buttons")
    except dbus.DBusException as error:
        logging.error(f"Android's Back button stays as it is: {error}")


def start():
    global settings
    if not Gio.SettingsSchemaSource.get_default().lookup(SCHEMA, True):
        return
    settings = Gio.Settings.new(SCHEMA)
    settings.connect("changed::navigation", lambda _settings, _key: apply())
