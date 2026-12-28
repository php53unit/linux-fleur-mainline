#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
here=$(cd "$(dirname "$0")"; pwd)
src="${PHOSH_SRC:?}/src"
cd "${1:?}"
export PYTHONDONTWRITEBYTECODE=1
/usr/bin/python3 "$here/test420.py"
: > phosh-config.h
cat > res.xml <<'EOF'
<gresources><gresource prefix="/mobi/phosh">
<file>ui/quick-setting.ui</file>
<file>ui/status-icon.ui</file>
<file>ui/status-page.ui</file>
</gresource></gresources>
EOF
glib-compile-resources --sourcedir="$src" --target=res.c --generate-source res.xml
for variant in gps log; do
  flags=()
  if test "$variant" = log; then flags+=(-DFLEUR_LOG); fi
  gcc -Wall "${flags[@]}" -DGPS_SOCKET='"/nonexistent/fleur-gps-test.sock"' -I"$src" -I. \
  "$src"/{quick-setting,status-page,status-icon}.c res.c "$here/test-tile.c" \
  $(pkg-config --cflags --libs gtk+-3.0 gio-2.0) -o "test-tile-$variant"
done
export XDG_RUNTIME_DIR="$PWD" GDK_BACKEND=broadway GIO_USE_VFS=local GSETTINGS_BACKEND=memory
export BROADWAY_DISPLAY=:$((100 + RANDOM % 400)) G_DEBUG=fatal-warnings
broadwayd --address=127.0.0.1 "$BROADWAY_DISPLAY" > broadway.log 2>&1 & server=$!
trap 'kill "$server" 2>/dev/null || :' EXIT
sleep .5
kill -0 "$server"
dbus-run-session -- ./test-tile-gps
dbus-run-session -- ./test-tile-log
dbus-run-session -- /usr/bin/python3 "$here/test420.py" --gtk
