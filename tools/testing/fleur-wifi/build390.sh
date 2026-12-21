#!/bin/bash
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
boot=$(realpath -e "$2")
dir=$3
mode=$4
[[ $mode == native || $mode == guest ]]
mkdir "$dir"
cp "$base"/v343/native351/{board.h,slot-b.h} "$dir/"
cp "$boot/wmt/miel-wmt-memory.h" "$dir/"
cp "$boot/view.h" "$dir/"
cp "$boot/sspm/layout.h" "$dir/"
cp "$boot/pwrap/miel-pwrap.h" "$dir/"
cp "$lab/vcn390.c" "$dir/"
echo 'obj-m := vcn390.o' >"$dir/Makefile"
if [[ $mode == guest ]]; then
    cp "$lab/mock390.h" "$dir/"
    echo 'ccflags-y += -DVIRT390' >>"$dir/Makefile"
fi
make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
    KBUILD_EXTRA_SYMBOLS="$boot/kernel/clk/Module.symvers $boot/pwrap/Module.symvers $boot/wmt/Module.symvers" modules
aarch64-linux-gnu-nm -u "$dir/vcn390.ko" >"$dir/symbols"
if [[ $mode == native ]]; then
    grep -q ' U miel_infra_view_begin$' "$dir/symbols"
    grep -q ' U miel_pwrap_view_begin$' "$dir/symbols"
    grep -q ' U miel_pwrap_snapshot$' "$dir/symbols"
    grep -q ' U reset_control_status$' "$dir/symbols"
    grep -q ' U miel_wmt_memory_get$' "$dir/symbols"
    if grep -E 'miel_vcn18_commit|clk_prepare|clk_disable|regulator_|smccc|wlan|request_firmware|writel' "$dir/symbols"; then
        exit 1
    fi
else
    grep -q ' U miel_consys_preflight_v2$' "$dir/symbols" && exit 1
    if grep -E 'miel_infra|miel_pwrap|reset_control|ioremap|writel|readl|miel_wmt_memory_get' "$dir/symbols"; then
        exit 1
    fi
fi
