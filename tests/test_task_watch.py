# SPDX-License-Identifier: GPL-3.0-or-later
"""python3 tests/test_task_watch.py"""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.modules["gbinder"] = mock.MagicMock()
from tools.helpers import task_watch

LIST = """RootTask id=49 bounds=[0,0][826,1742] displayId=0 userId=0
  taskId=49: org.fdroid.fdroid/org.fdroid.IconActivity bounds=[0,0][826,1742] userId=0 visible={} topActivity=ComponentInfo{{x}}
RootTask id=1 bounds=[0,0][826,1742] displayId=0 userId=0
  taskId=7: io.furios.launcher/io.furios.launcher.MainActivity bounds=[0,0][826,1742] userId=0 visible={} topActivity=ComponentInfo{{y}}
"""

class TaskWatchTest(unittest.TestCase):
    def test_event_names_the_app_once(self):
        self.assertIsNone(task_watch.closed_package("[52,removeChild]"))
        self.assertEqual(task_watch.closed_package(
            "[52,removeChild:removeChild last r=TaskFragment{1a mode=fullscreen} in "
            "t=Task{10 #52 type=standard A=1000:com.android.settings}]"), "com.android.settings")

    def test_front_app(self):
        apps = {"org.fdroid.fdroid", "io.furios.launcher"}
        self.assertEqual(task_watch.parse_tasks(LIST.format("true", "false")),
                         (apps, "org.fdroid.fdroid"))
        self.assertEqual(task_watch.parse_tasks(LIST.format("false", "true")), (apps, ""))

    def test_only_reports_apps_with_no_screen_left(self):
        for output, package, expected in (
                (LIST.format("true", "false"), "com.android.settings",
                 [("com.android.settings", "org.fdroid.fdroid")]),
                (LIST.format("true", "false"), "org.fdroid.fdroid", []),
                ("", "com.android.settings", [])):
            seen = []
            done = subprocess.CompletedProcess([], 0, output, "")
            with mock.patch.object(task_watch.subprocess, "run", return_value=done), \
                    mock.patch.object(task_watch.time, "sleep"):
                task_watch.check(package, lambda *found: seen.append(found))
            self.assertEqual(seen, expected)

if __name__ == "__main__":
    unittest.main()
