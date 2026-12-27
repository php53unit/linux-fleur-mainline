#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir "$1"
cd "$1"
gcc -Wall -Werror -fPIC -shared "$here/fleur-clock.c" $(pkg-config --cflags --libs gtk+-3.0) -o clock.so
aarch64-linux-gnu-gcc -Wall -Werror -fPIC -shared -nostdlib "$here/fleur-clock.c" \
    $(pkg-config --cflags gtk+-3.0) -o libfleur-clock.so
gcc -Wall -Werror "$here/test-fleur-clock.c" $(pkg-config --cflags --libs gtk+-3.0) -o clock-test
python3 - <<'PY'
def child(text, width, end=False):
    packing = '<packing><property name="pack-type">end</property></packing>' if end else ''
    return f'<child><object class="GtkLabel"><property name="width-request">{width}</property><property name="label">{text}</property></object>{packing}</child>'
def row(a,b,c):
    return f'<child><object class="GtkBox"><property name="height-request">44</property>{a}<child type="center">{b}</child>{c}</object></child>'
bar = row(child('▰ 3.5G  ◉  ᛒ',100), '<object class="GtkLabel" id="lbl_clock"/>', child('▰ 100%',68,True))
shade = row(child('●',52),'''<object class="GtkBox"><property name="orientation">vertical</property>
<child><object class="GtkLabel" id="lbl_clock2"><property name="name">old</property></object></child>
<child><object class="GtkLabel" id="lbl_date"/></child></object>''',child('⏻',52,True))
open('clock.ui','w').write(f'''<interface><template class="PhoshTopPanel" parent="GtkOffscreenWindow">
<child><object class="GtkBox"><property name="orientation">vertical</property>{bar}{shade}</object></child>
</template></interface>''')
PY
export XDG_RUNTIME_DIR="$PWD" GDK_BACKEND=broadway GSETTINGS_BACKEND=memory GIO_USE_VFS=local
export BROADWAY_DISPLAY=:$((100 + RANDOM % 400)) G_DEBUG=fatal-warnings
broadwayd --address=127.0.0.1 "$BROADWAY_DISPLAY" >broadway.log 2>&1 & server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$server"
dbus-run-session -- env GTK_MODULES="$PWD/clock.so" ./clock-test

