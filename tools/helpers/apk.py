# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads an APK's name, version and icon without Android, using aapt."""

import re
import subprocess
import zipfile

MAX_ICON = 4 * 1024 * 1024

VALUE = r"'((?:\\.|[^'\\])*)'"

class NotAnApk(Exception):
    pass

def unquote(text):
    return re.sub(r"\\(.)", r"\1", text)

def parse(badging, languages=()):
    """Turn the output of `aapt dump badging` into a dict."""
    found = re.search(rf"^package: name={VALUE}", badging, re.M)
    if not found:
        raise NotAnApk("no package name")
    info = {"package": unquote(found[1]), "version": "", "icon": None}
    found = re.search(rf"^package: .*? versionName={VALUE}", badging, re.M)
    if found:
        info["version"] = unquote(found[1])

    labels = {key or "": unquote(value) for key, value in
              re.findall(rf"^application-label(?:-([\w-]+))?:{VALUE}", badging, re.M) if value}
    names = [labels.get(language) for language in (*languages, "")]
    info["name"] = next((name for name in names if name), info["package"])

    # Vector icons are XML, which only Android can draw.
    icons = [(int(size), unquote(path)) for size, path in
             re.findall(rf"^application-icon-(\d+):{VALUE}", badging, re.M)]
    icons = [icon for icon in icons if icon[1].lower().endswith((".png", ".webp", ".jpg"))]
    if icons:
        info["icon"] = max(icons)[1]
    return info

def read(path, languages=()):
    try:
        result = subprocess.run(["aapt", "dump", "badging", path], capture_output=True,
                                text=True, errors="replace", timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise NotAnApk(str(error)) from error
    # aapt can fail late, on parts that don't matter here.
    info = parse(result.stdout, languages)
    icon, info["icon"] = info["icon"], None
    if icon:
        try:
            with zipfile.ZipFile(path) as apk:
                if apk.getinfo(icon).file_size <= MAX_ICON:
                    info["icon"] = apk.read(icon)
        except (KeyError, OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            pass
    return info
