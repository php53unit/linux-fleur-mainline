#!/bin/bash
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
base=$1
boot=$2
dir=$3
mkdir "$dir"
cp "$boot/consys/preflight.h" "$dir/"
echo "55cf2ed7f70e3967418e668ff6313bca75f09e4a587360c5c5d66a7c42b51802  $dir/preflight.h" | sha256sum -c -
cp "$base"/v343/native351/{board.h,slot-b.h} "$dir/"
cp "$lab/passive381.c" "$dir/"
echo 'obj-m := passive381.o' >"$dir/Makefile"
if [[ $4 == guest ]]; then
    cp "$lab/mock381.h" "$dir/"
    echo 'ccflags-y += -DVIRT381' >>"$dir/Makefile"
fi
make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
    KBUILD_EXTRA_SYMBOLS="$boot/spm/Module.symvers $boot/consys/Module.symvers" modules
aarch64-linux-gnu-nm -u "$dir/passive381.ko" >"$dir/symbols"
if grep -E 'ioremap|regulator_|clk_|reset_control_(assert|deassert|reset)|smccc|writel|wlan' "$dir/symbols"; then exit 1; fi
if [[ $4 == native ]]; then
    grep -q ' U miel_scpsys_snapshot$' "$dir/symbols"
    grep -q ' U reset_control_status$' "$dir/symbols"
else
    grep -q ' U miel_consys_preflight_v2$' "$dir/symbols"
fi
