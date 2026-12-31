# SPDX-License-Identifier: GPL-3.0-or-later

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import gbinder
except ImportError:
    sys.modules["gbinder"] = mock.MagicMock()

from tools.actions import statechange_server


class PackageStateTest(unittest.TestCase):
    def setUp(self):
        self.props = {}
        patcher = mock.patch.object(statechange_server.helpers.lxc, "getprop",
                                    side_effect=lambda name: self.props.get(name, ""))
        patcher.start()
        self.addCleanup(patcher.stop)
        # No bus: __init__ registers a D-Bus object
        cls = statechange_server.StateChangeInterface
        self.server = cls.__new__(cls)
        self.server.package_lock = statechange_server.threading.Lock()
        self.server.package_state = ("", "", "")
        self.sent = []
        self.server.packageStateChanged = lambda *change: self.sent.append(change)

    def change(self, action, name):
        self.props = {"furios.android.package.action": action,
                      "furios.android.package.name": name,
                      "furios.android.package.uid": "0"}
        self.server.check_package_state()

    def test_removing_the_app_just_installed(self):
        self.change("0", "org.example.app")
        self.change("1", "org.example.app")
        self.change("0", "org.example.app")
        self.assertEqual(self.sent, [(0, "org.example.app", 0), (1, "org.example.app", 0),
                                     (0, "org.example.app", 0)])

    def test_a_watcher_thread_reports_the_removal(self):
        self.change("0", "org.example.app")
        self.server.stop_monitoring = False
        self.server.is_rootfs_mounted = lambda: True

        def propwatch(name):
            self.props["furios.android.package.action"] = "1"
            self.server.stop_monitoring = True
            return "1"
        self.server.propwatch = propwatch
        with mock.patch.object(statechange_server, "running", True):
            self.server.monitor_package_state("furios.android.package.action")
        self.assertEqual(self.sent[-1], (1, "org.example.app", 0))

    def test_both_watchers_report_a_change_once(self):
        self.change("1", "org.example.app")
        self.change("1", "org.example.app")
        self.assertEqual(self.sent, [(1, "org.example.app", 0)])

    def test_nothing_before_the_first_change(self):
        self.server.check_package_state()
        self.change("", "org.example.app")
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
