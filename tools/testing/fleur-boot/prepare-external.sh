#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# В архиве уже есть Gen4m для API radio_idx и поддержка кнопки.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
lab="$root/tools/testing"
archive=$(realpath -e "${1:?Укажите external-6.18.71.tar.gz}")
out=$(realpath -e "${2:?Укажите каталог, содержащий build}")
test ! -e "$out/external"
test ! -e "$out/make-ext"
test "$(sha256sum "$archive" | cut -d' ' -f1)" = 5c0a5850f2089c65c11953e4c10b2b959ce0e70aa69832120351e8cea1e91936
tar xzf "$archive" -C "$out"
p="$out/external/pwrap"
grep -q '^#include "power-key.h"$' "$p/miel-pwrap.c"
grep -q '^#include "native32.h"$' "$p/miel-pwrap.c"
sed -i '/^#include "native32.h"$/a #include "md1-rail411.h"' "$p/miel-pwrap.c"
cp "$root/include/linux/miel-pwrap-md1.h" "$p/md1-rail411-api.h"
cp "$lab/fleur-lte/md1-rail411.h" "$lab/fleur-power/miel-rtc.h" "$p/"
patch -d "$out/external" --fuzz=0 -p1 --batch < "$lab/fleur-power/miel-rtc.diff"
patch -d "$out/external" --fuzz=0 -p1 --batch < "$lab/fleur-boot/sspm-share.diff"
cp "$lab/fleur-audio/miel-audio.h" "$lab/fleur-audio/miel-audio-policy.h" "$p/"
patch -d "$out/external" --fuzz=0 -p1 --batch < "$lab/fleur-audio/miel-audio.diff"
