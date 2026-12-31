#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Создаём отдельный экземпляр исходников поставщика из проверенной сборки v23.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
k=$(realpath -e "$1")
src=$(realpath -e "$2")
out=$(realpath -m "$3")
export LOCALVERSION= ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
mkdir "$out"
cd "$src"
sha256sum -c - <<'HASH'
ab596abb62351129d67ee711fbc2e62f64a8a609837c45bb5e39d73f8d423a17  pwrap/miel-pwrap.c
103ab68f7dba1d622e6eca656bbd4e5574fe0e2c053fa423597ea226b88e761a  pwrap/miel-rtc.h
HASH
cmp "$lab/power-key.h" pwrap/power-key.h
find . -type f -name '*.h' ! -path './refs/*' -exec cp --parents {} "$out" \;
cp --parents pwrap/miel-pwrap.c pwrap/power449.inc "$out"
ln -s "$(realpath -e refs)" "$out/refs"
cd "$out"
cp "$lab/wake24.h" pwrap/
sed -i -e '/^#include "miel-audio.h"/a #include "wake24.h"' \
    -e '/^\s*miel_audio_stop();/i\	wk.ready = false;\n	wk_stop();' \
    -e '/pr_warn("miel-pwrap: audio unavailable/a\	wk.ready = power_input \&\& miel_rtc_pdev;' pwrap/miel-pwrap.c
grep -q 'wk.ready = power_input && miel_rtc_pdev;' pwrap/miel-pwrap.c
grep -q 'wk_stop();' pwrap/miel-pwrap.c
echo 'obj-m := pwrap/miel-pwrap.o' > Makefile
make -s -C "$k" M="$out" W=1 modules
diff -u <(modinfo -F depends "$src/pwrap/miel-pwrap.ko") <(modinfo -F depends pwrap/miel-pwrap.ko)
exports() { aarch64-linux-gnu-nm "$1" | awk '/__ksymtab_/ {print $3}' | sort; }
diff -u <(exports "$src/pwrap/miel-pwrap.ko") <(exports pwrap/miel-pwrap.ko)
modinfo -F vermagic pwrap/miel-pwrap.ko
