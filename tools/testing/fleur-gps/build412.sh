#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Берём только сборку владельца, уже проверенную при загрузке A с UFS.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
kdir=$(realpath -e "$2")
out=$(realpath -m "$3")
test "$(sha256sum "$base/conn/conn405.ko" | cut -d' ' -f1)" = 0bb4b1bb9ece72351fe86e71de985025f3dc8df8e58899c4035ba370c2948b82
test "$(cat "$kdir/include/config/kernel.release")" = 6.18.71-fleur
grep -q 'androidboot.slot_suffix=_a' "$base/conn/slot-b.h"
mkdir "$out"
mkdir "$out/conn"
cp "$base/ufs-a.h" "$out/"
cp "$base"/conn/{Makefile,*.inc,*.h,conn405.c} "$out/conn/"
cp "$lab/../fleur-wifi/owner407.inc" "$lab"/{gps412.inc,diag413.inc} "$lab/../fleur-bluetooth/bt411.inc" "$out/conn/"
echo 'ccflags-y += -DMIEL412' >> "$out/conn/Makefile"
make -s -C "$kdir" M="$out/conn" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    LOCALVERSION= W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$base/Module.symvers" modules
strings "$out/conn/conn405.ko" | grep -x 'stpgps2'
echo MIEL_GPS412_BUILD_OK

