#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds the overlay APKs that give Android apps a Back button.
# Needs aapt2, zipalign, apksigner and keytool.
#   build.sh framework-res.apk KEYSTORE OUTPUT-FOLDER
# framework-res.apk comes from the phone's Android image. The keystore is made
# if it doesn't exist; keep it, so later builds have the same signature.
set -eu
[ $# = 3 ] || { echo "usage: $0 framework-res.apk keystore output-folder" >&2; exit 1; }
here=$(dirname "$0")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$3"

if [ ! -f "$2" ]; then
    keytool -genkeypair -keystore "$2" -storepass android -alias overlay -keyalg RSA \
        -keysize 2048 -validity 10000 -dname "CN=Andromeda overlays" 2>/dev/null
fi
for part in bar buttons keyboard hidden; do
    aapt2 compile --dir "$here/$part/res" -o "$tmp/$part.zip"
    aapt2 link -I "$1" --manifest "$here/$part/AndroidManifest.xml" --no-resource-deduping \
        -o "$tmp/$part.apk" "$tmp/$part.zip"
    zipalign -f 4 "$tmp/$part.apk" "$3/AndromedaNavbar-$part.apk"
    apksigner sign --ks "$2" --ks-pass pass:android --v4-signing-enabled false \
        "$3/AndromedaNavbar-$part.apk"
done
ls -l "$3"
