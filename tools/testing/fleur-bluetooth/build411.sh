#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Используется подготовленная сборка v410 со всеми экспортами Wi-Fi.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "${1:?каталог external сборки v410}")
kdir=$(realpath -e "${2:?каталог ядра с CONFIG_BT=y}")
out=$(realpath -e "${3:?пустой каталог результата}")
test -z "$(ls -A "$out")"
grep -qx 'CONFIG_BT=y' "$kdir/.config"
test -s "$kdir/Module.symvers"
test -s "$base/Module.symvers"
# Все ранние модули образа должны совпадать с версией ядра.
test "$(cat "$kdir/include/config/kernel.release")" = "$(modinfo -F vermagic "$base/pwrap/miel-pwrap.ko" | cut -d' ' -f1)"
mkdir "$out/conn"
cp "$base"/conn/{*.h,*.inc,conn405.c,Makefile} "$out/conn/"
cp "$lab/../fleur-wifi/owner407.inc" "$out/conn/"
cp "$lab"/{stp411.h,bt411.inc} "$out/conn/"
echo 'ccflags-y += -DMIEL411' >> "$out/conn/Makefile"
make -C "$kdir" M="$out/conn" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION= \
    W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$base/Module.symvers" modules
aarch64-linux-gnu-nm -u "$out/conn/conn405.ko" | grep -q ' U hci_register_dev$'
echo MIEL_BT411_BUILD_OK
