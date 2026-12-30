# SPDX-License-Identifier: GPL-3.0-or-later
"""python3 tests/test_installer.py"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.modules["gbinder"] = mock.MagicMock()

from tools.actions import installer
from tools.helpers import apk

BADGING = r"""package: name='org.example.app' versionCode='7' versionName='1.2' platformBuildVersionName='13'
application-label:'It\'s an app'
application-label-lt:'Programa'
application-icon-160:'res/a.png'
application-icon-640:'res/b.png'
application-icon-65534:'res/c.xml'
"""

class ApkTest(unittest.TestCase):
    def test_reads_name_version_and_biggest_picture(self):
        info = apk.parse(BADGING, ["lt-LT", "lt"])
        self.assertEqual(info, {"package": "org.example.app", "version": "1.2",
                                "name": "Programa", "icon": "res/b.png"})
        self.assertEqual(apk.parse(BADGING, ["de"])["name"], "It's an app")

    def test_other_files_are_refused(self):
        with self.assertRaises(apk.NotAnApk):
            apk.parse("")
        with self.assertRaises(apk.NotAnApk):
            apk.read(__file__)

    def test_android_answers(self):
        self.assertIsNone(installer.explain("Success"))
        self.assertIn("newer version", installer.explain(
            "Failure [INSTALL_FAILED_VERSION_DOWNGRADE: Downgrade detected]"))
        self.assertIn("INSTALL_FAILED_NEW", installer.explain("Failure [INSTALL_FAILED_NEW: x]"))
        self.assertTrue(installer.explain(""))

if __name__ == "__main__":
    unittest.main()
