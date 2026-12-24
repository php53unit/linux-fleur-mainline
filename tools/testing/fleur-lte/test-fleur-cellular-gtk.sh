#!/bin/bash
set -euo pipefail
: "${PHOSH_SRC:?Укажите исходное дерево Phosh 0.46}"
here=$(cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d /tmp/fleur-gtk-test.XXXXXX)
trap 'if [[ -n ${server:-} ]]; then kill "$server" 2>/dev/null || :; fi; rm -rf -- "$tmp"' EXIT
src="$PHOSH_SRC/src"
: > "$tmp/phosh-config.h"
cat > "$tmp/res.xml" <<'EOF'
<gresources><gresource prefix="/mobi/phosh">
  <file>ui/quick-setting.ui</file>
  <file>ui/status-icon.ui</file>
  <file>ui/status-page.ui</file>
  <file alias="icons/scalable/status/mobile-data-symbolic.svg">../data/icons/mobile-data-symbolic.svg</file>
  <file alias="icons/scalable/status/mobile-data-disabled-symbolic.svg">../data/icons/mobile-data-disabled-symbolic.svg</file>
</gresource></gresources>
EOF
glib-compile-resources --sourcedir="$src" --target="$tmp/res.c" --generate-source "$tmp/res.xml"
# Имитация ручного запроса в частном каталоге. Реальный nmcli в тесте не вызывается.
cat > "$tmp/manual.py" <<'MOCK'
import os
import sys
from pathlib import Path
log = Path(os.environ["XDG_STATE_HOME"]) / "manual"
first = not log.exists()
with log.open("a") as out:
    print(*sys.argv[1:], file=out)
sys.exit(5 if first else 0)
MOCK
gcc -DFLEUR_DATA_HELPER=\""$tmp/manual.py"\" -Wall -Wno-unused-parameter -Wno-missing-field-initializers \
  -I"$src" -I"$here" -I"$tmp" "$src"/{quick-setting,status-page,status-icon}.c \
  "$tmp/res.c" "$here/test-fleur-cellular-gtk.c" \
  $(pkg-config --cflags --libs gtk+-3.0 gio-2.0) -o "$tmp/test"
export XDG_STATE_HOME="$tmp/state" XDG_RUNTIME_DIR="$tmp" GDK_BACKEND=broadway GIO_USE_VFS=local GSETTINGS_BACKEND=memory
export BROADWAY_DISPLAY=:$((100 + RANDOM % 400)) G_DEBUG=fatal-warnings
broadwayd --address=127.0.0.1 "$BROADWAY_DISPLAY" >"$tmp/broadway.log" 2>&1 & server=$!
sleep 1
kill -0 "$server"
dbus-run-session -- bash -c 'export DBUS_SYSTEM_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"; "$1"' _ "$tmp/test"
