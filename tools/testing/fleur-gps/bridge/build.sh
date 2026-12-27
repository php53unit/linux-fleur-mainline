#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
umask 077
sdk=$(realpath "$1")
out=$(realpath -m "$2")
tools="$sdk/build-tools/android-15"
android="$sdk/platforms/android-35/android.jar"
mkdir "$out"
mkdir "$out/classes" "$out/dex"
cd "$(dirname "$0")"
javac -encoding UTF-8 --release 8 -classpath "$android" -d "$out/classes" Main.java Feed.java
"$tools/d8" --min-api 31 --lib "$android" --output "$out/dex" "$out"/classes/org/fleur/gnss/*.class
"$tools/aapt" package -f -M AndroidManifest.xml -I "$android" -F "$out/raw.apk" "$out/dex"
"$tools/zipalign" -f 4 "$out/raw.apk" "$out/aligned.apk"
# Локальная подпись APK. Секрет передаётся только через окружение сборки.
export FLEUR_SIGN_PASS
FLEUR_SIGN_PASS=$(openssl rand -hex 24)
trap 'unset FLEUR_SIGN_PASS; unlink "$out/oneshot.p12" 2>/dev/null || true' EXIT
keytool -genkeypair -alias local -keyalg RSA -keysize 3072 -validity 3650 -dname 'CN=Fleur GPS local' \
    -keystore "$out/oneshot.p12" -storetype PKCS12 -storepass:env FLEUR_SIGN_PASS
"$tools/apksigner" sign --ks "$out/oneshot.p12" --ks-pass env:FLEUR_SIGN_PASS \
    --out "$out/GPS.apk" "$out/aligned.apk"
"$tools/apksigner" verify --verbose "$out/GPS.apk"
"$tools/aapt" dump permissions "$out/GPS.apk" | tee "$out/permissions.txt"
if grep -q 'INTERNET' "$out/permissions.txt"; then exit 1; fi
unzip -t "$out/GPS.apk" | grep -F classes.dex
