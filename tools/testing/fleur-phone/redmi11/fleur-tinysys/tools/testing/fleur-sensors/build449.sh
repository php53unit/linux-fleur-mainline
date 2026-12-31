#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
kernel=$(realpath -e "$1")
owners=$(realpath -e "$2")
out=$(realpath -m "$3")
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
mkdir "$out"
cp "$src"/{imu449.h,nano413.h,nano415.h,fleur_tinysys.c} "$out/"
cp "$src/../fleur-boot/ufs/ufs-a.h" "$out/"
echo 'obj-m := fleur_tinysys.o' > "$out/Makefile"
make -s -C "$kernel" M="$out" KBUILD_EXTRA_SYMBOLS="$owners/Module.symvers" W=1 KCFLAGS=-Werror modules
modinfo -F vermagic "$out/fleur_tinysys.ko"
