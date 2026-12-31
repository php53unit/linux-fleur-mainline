#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "${PHOSH_SRC:?Укажите исходники Phosh 0.46}/src")
cd "${1:?Укажите каталог тестов}"
export PHOSH_SRC="${src%/src}"
CC=gcc bash "$here/build.sh" "$PWD/compiled"
mkdir -p modules
cp compiled/*.so modules/
cat >test.xml <<'EOF'
<gresources><gresource prefix="/mobi/phosh">
<file>ui/quick-setting.ui</file>
<file>ui/status-icon.ui</file>
<file>ui/status-page.ui</file>
</gresource></gresources>
EOF
: > phosh-config.h
glib-compile-resources --sourcedir="$src" --target=test-res.c --generate-source test.xml
flags=(-I. -Icompiled -I"$src" $(pkg-config --cflags gtk+-3.0 gio-2.0)
       ${HANDY_CFLAGS:-$(pkg-config --cflags libhandy-1)})
sources=("$src"/{quick-setting,status-page,status-icon}.c test-res.c "$here/test-scale.c")
gcc -Wall -Wl,--export-dynamic "${flags[@]}" "${sources[@]}" \
    $(pkg-config --libs gtk+-3.0 gio-2.0) -l:libhandy-1.so.0 -o test-scale
if test "${TEST_ARM64:-0}" = 1; then
  aarch64-linux-gnu-gcc -Wall -shared -nostdlib -fPIC -DTEST_SHARED \
      "${flags[@]}" "${sources[@]}" -lgcc -o test-arm64.so
fi
runtime=$(mktemp -d "$PWD/runtime.XXXXXXXX")
export XDG_RUNTIME_DIR="$runtime" GDK_BACKEND=broadway GIO_USE_VFS=local GSETTINGS_BACKEND=memory
export BROADWAY_DISPLAY=:$((100 + RANDOM % 400)) G_DEBUG=fatal-warnings
broadwayd --address=127.0.0.1 "$BROADWAY_DISPLAY" >broadway.log 2>&1 & server=$!
trap 'kill "$server" 2>/dev/null || :' EXIT
sleep .4
kill -0 "$server"
for start in 300 150 200; do
  dbus-run-session -- ./test-scale "$start"
done
