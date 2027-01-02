#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Gives Android apps a Back button at the bottom, or takes it away.
# Run as root on the phone, with Android off.
#   install.sh FOLDER-WITH-APKS
#   install.sh --remove
set -eu

WORK=/var/lib/andromeda
TARGET=$WORK/overlay/system/product/overlay
MAIN_INSTALL=/dev/furios/furios-rootfs

die() { echo "$1" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "Run this as root."
[ $# = 1 ] || die "usage: $0 folder-with-apks | --remove"
if [ "$(findmnt -no SOURCE /)" = "$MAIN_INSTALL" ] && [ "${ALLOW_MAIN:-}" != 1 ]; then
    die "This is the main install. Use the test install, or set ALLOW_MAIN=1."
fi
if mountpoint -q "$WORK/rootfs"; then
    die "Android is running. Turn it off in Settings first."
fi

if [ "$1" = --remove ]; then
    rm -f "$TARGET"/AndromedaNavbar-*.apk
    echo "Removed. The button is gone at the next start."
    exit 0
fi
for part in bar buttons keyboard hidden; do
    [ -f "$1/AndromedaNavbar-$part.apk" ] || die "No such file: $1/AndromedaNavbar-$part.apk"
done
grep -q '^mount_overlays = True' "$WORK/andromeda.cfg" || die "Overlays are off in andromeda.cfg."
mkdir -p "$TARGET"
install -m 644 "$1"/AndromedaNavbar-*.apk "$TARGET/"
echo "Installed. Start Android."
