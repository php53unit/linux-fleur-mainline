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
cp "$boot/view.h" "$dir/"
cp "$boot/sspm/layout.h" "$dir/"
cp "$boot/pwrap/miel-pwrap.h" "$dir/"
cp "$lab/pulse393-api.h" "$dir/"
cp "$lab/conn400.c" "$dir/"
echo 'obj-m := conn400.o' >"$dir/Makefile"
if [[ $mode == guest ]]; then
    cp "$lab/mock400.h" "$dir/"
    echo 'ccflags-y += -DVIRT400' >>"$dir/Makefile"
fi
extra="$boot/kernel/clk/Module.symvers"
if [[ $mode == native ]]; then
    [[ -n ${PWRAP_SYMVERS:-} ]]
    extra="$extra $PWRAP_SYMVERS"
fi
make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
    KBUILD_EXTRA_SYMBOLS="$extra" modules
aarch64-linux-gnu-nm -u "$dir/conn400.ko" >"$dir/symbols"
if [[ $mode == native ]]; then
    for sym in miel_infra_view_begin miel_pwrap_snapshot miel_pwrap_vcn393_switch \
               regulator_get_optional regulator_get_voltage regulator_is_enabled \
               regulator_put reset_control_acquire reset_control_release \
               reset_control_assert reset_control_deassert \
               reset_control_status reset_control_put; do
        grep -q " U $sym\$" "$dir/symbols"
    done
    if grep -E 'miel_vcn18_commit|regulator_enable|regulator_disable|clk_prepare|clk_disable|smccc|wlan|request_firmware' "$dir/symbols"; then
        exit 1
    fi
else
    if grep -E 'miel_infra|miel_pwrap|miel_scpsys|miel_wmt|reset_control|regulator_|ioremap|writel|readl|smccc|wlan|request_firmware' "$dir/symbols"; then
        exit 1
    fi
fi
