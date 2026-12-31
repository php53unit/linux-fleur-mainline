#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Проверяем реальные библиотеки телефона без его D-Bus, звука и дисплея.
set -euo pipefail
links=$(ldd -r ./result 2>&1)
if grep -E 'not found|undefined symbol' <<<"$links"; then
    exit 1
fi
if [[ $1 == pipewire ]]; then
    python3 -c 'import ctypes; ctypes.CDLL("./result").spa_handle_factory_enum'
    exit 0
fi
./result --version
for ui in quick-settings top-panel; do
    resource=/mobi/phosh/ui/$ui.ui
    for file in /usr/libexec/phosh ./result; do
        gresource extract "$file" "$resource" | sha256sum
    done > "/tmp/$ui"
    [[ $(sort -u "/tmp/$ui" | wc -l) == 1 ]]
done
export XDG_RUNTIME_DIR=/tmp/runtime GDK_BACKEND=broadway BROADWAY_DISPLAY=:5
mkdir -m 700 "$XDG_RUNTIME_DIR"
broadwayd :5 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for ((i=0; i<100; i++)); do
    [[ -S "$XDG_RUNTIME_DIR/broadway6.socket" ]] && break
    sleep 0.05
done
build/tests/test-audio-settings
