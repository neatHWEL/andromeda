# SPDX-License-Identifier: GPL-3.0-or-later
"""Notices when Android has closed the last screen of an app.

The host keeps a window per app. When an app ends by itself, for example with
Back, Android has nothing left to draw there and the window would stay, frozen.
"""

import logging
import re
import subprocess
import threading
import time

import tools.config

LAUNCHER = "io.furios.launcher"

def attach(*command):
    return ["lxc-attach", "-P", tools.config.defaults["lxc"], "-n", "andromeda", "--clear-env",
            "--", *command]

def closed_package(line):
    """The app in a wm_task_removed event. Only one line per task names it."""
    found = re.search(r"\bA=\d+:([\w.]+)", line)
    return found[1] if found else None

def parse_tasks(output):
    """All apps with a screen, and the one in front, from `am stack list`."""
    tasks = re.findall(r"^\s*taskId=\d+: ([\w.]+)/.*?\bvisible=(true|false)", output, re.M)
    front = next((package for package, visible in tasks if visible == "true"), "")
    return {package for package, _ in tasks}, "" if front == LAUNCHER else front

def check(package, on_closed):
    # Another screen of the same app may be opening.
    time.sleep(0.5)
    result = subprocess.run(attach("/system/bin/sh", "-c", "PATH=/system/bin; am stack list"),
                            stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            errors="replace", check=False)
    if result.returncode or "taskId=" not in result.stdout:
        return
    packages, front = parse_tasks(result.stdout)
    if package not in packages:
        on_closed(package, front)

def start(is_current, on_closed):
    """Watch in a thread for as long as is_current() is true."""
    def watch():
        while is_current():
            process = subprocess.Popen(
                attach("/system/bin/logcat", "-b", "events", "-v", "raw", "-T", "1",
                       "-s", "wm_task_removed"),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, errors="replace")
            for line in process.stdout:
                # The first one can be old; check() looks at the present.
                package = closed_package(line)
                if package and is_current():
                    try:
                        check(package, on_closed)
                    except OSError as error:
                        logging.error(f"Couldn't list Android's tasks: {error}")
            process.wait()
            # Android isn't up yet, or it's stopping.
            time.sleep(3)
    threading.Thread(target=watch, daemon=True).start()
