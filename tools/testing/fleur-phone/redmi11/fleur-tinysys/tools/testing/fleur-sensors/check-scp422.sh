#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Проверка на ПК. Не меняет конфигурацию рабочего ядра, ничего не загружает.
set -euo pipefail
umask 077
src=$(cd "$(dirname "$0")/../../.." && pwd)
kernel=$(realpath -e "$1")
stock=$(realpath -e "$2")
out=$(realpath -m "$3")
mkdir "$out"
cd "$stock"
sha256sum --check --strict <<'SHA'
992430ebce5940d2209143500376fd07f38a27562ded038eaff11ea18e66559a  mt6785/scp_ipi.h
57f4d152b7354f03834ae18d0770ff68b6c9909de59c351394b62cd9c6542af6  mt6785/scp_helper.h
c16d6191bf07eff49d982af8bd2fe0beb63be2359c97914d5ac96cdacf843934  v01/scp_ipi.c
SHA
# Для формата сообщений заголовки регистров не нужны.
cp mt6785/scp_ipi.h "$out/"
: > "$out/scp_reg.h"
cat > "$out/abi.c" <<'C'
#include <stddef.h>
#include "scp_ipi.h"
_Static_assert(IPI_WDT == 0 && IPI_SENSOR == 8 && IPI_SCP_A_READY == 12, "IPI");
_Static_assert(sizeof(struct share_obj) == 288, "size");
_Static_assert(offsetof(struct share_obj, len) == 4, "length");
_Static_assert(offsetof(struct share_obj, share_buf) == 16, "payload");
C
gcc -std=c11 -fsyntax-only "$out/abi.c"
aarch64-linux-gnu-gcc -std=c11 -fsyntax-only "$out/abi.c"

build="$out/build"
mod="$out/modules"
mkdir "$mod" "$build"
cp "$kernel/.config" "$build/"
"$src/scripts/config" --file "$build/.config" --module MTK_SCP
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
make -s -C "$src" O="$build" olddefconfig
grep -qx CONFIG_MTK_SCP=m "$build/.config"
grep -qx CONFIG_RPMSG_MTK_SCP=m "$build/.config"
# Список экспортов подходит только при неизменных остальных параметрах.
filter() { grep -vE '^(# )?CONFIG_(RPMSG_)?MTK_SCP(=| )' "$1"; }
diff -u <(filter "$kernel/.config") <(filter "$build/.config")
make -sj4 -C "$src" O="$build" modules_prepare
cmp "$kernel/include/config/kernel.release" "$build/include/config/kernel.release"
cp "$kernel/Module.symvers" "$build/"
cp "$src"/drivers/remoteproc/{mtk_scp.c,mtk_scp_ipi.c,mtk_common.h,remoteproc_internal.h} \
   "$src"/drivers/rpmsg/{mtk_rpmsg.c,rpmsg_internal.h} "$mod/"
grep -hE '^obj-\$\(CONFIG_(RPMSG_)?MTK_SCP\)' "$src"/drivers/{remoteproc,rpmsg}/Makefile > "$mod/Makefile"
make -sj4 -C "$build" M="$mod" modules
for name in mtk_scp mtk_scp_ipi mtk_rpmsg; do
    test "$(modinfo -F name "$mod/$name.ko")" = "$name"
    modinfo -F vermagic "$mod/$name.ko" | grep -w aarch64
done
echo SCP422_BUILD_OK
