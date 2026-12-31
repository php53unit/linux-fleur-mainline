#!/bin/bash
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
boot=$(realpath -e "$2")
dir=$3
mode=$4
[[ $mode == native || $mode == guest ]]
mkdir "$dir"
cp "$lab/preflight383.h" "$dir/"
cp "$base"/v343/native351/{board.h,slot-b.h} "$dir/"
cp "$lab/passive383.c" "$dir/"
echo 'obj-m := passive383.o' >"$dir/Makefile"
if [[ $mode == guest ]]; then
    cp "$lab/mock383.h" "$dir/"
    echo 'ccflags-y += -DVIRT383' >>"$dir/Makefile"
fi
make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
    KBUILD_EXTRA_SYMBOLS="$boot/spm/Module.symvers $boot/consys/Module.symvers" modules
aarch64-linux-gnu-nm -u "$dir/passive383.ko" >"$dir/symbols"
if grep -E 'ioremap|regulator_|clk_|reset_control_(assert|deassert|reset)|smccc|writel|wlan' "$dir/symbols"; then exit 1; fi
if [[ $mode == native ]]; then
    grep -q ' U miel_scpsys_snapshot$' "$dir/symbols"
    grep -q ' U reset_control_status$' "$dir/symbols"
    # В том же дереве собираем расширенный preflight и пересобранный spm-diag,
    # чтобы клиенты struct pf_report_v2 имели одинаковую раскладку.
    kit="$dir/kit"
    mkdir -p "$kit"
    cp -a "$boot"/{consys,spm,sspm,scpsys,pwrap,kernel} "$kit/"
    cp "$boot/view.h" "$kit/view.h"
    cp "$lab/preflight383.h" "$kit/consys/preflight.h"
    cp "$lab/preflight383.h" "$kit/consys/preflight383.h"
    cp "$lab/miel-consys-preflight383.c" "$kit/consys/miel-consys-preflight.c"
    rm -f "$kit/consys"/*.o "$kit/consys"/*.ko "$kit/consys"/.*.cmd "$kit/consys/modules.order"
    make -s -C "$KDIR" M="$kit/consys" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
        W=1 KCFLAGS=-Werror modules
    printf 'obj-m := miel-spm-diag.o\n' >"$kit/spm/Makefile"
    rm -f "$kit/spm"/*.o "$kit/spm"/*.ko "$kit/spm"/.*.cmd \
        "$kit/spm/modules.order" "$kit/spm/Module.symvers"
    make -s -C "$KDIR" M="$kit/spm" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
        W=1 KCFLAGS=-Werror \
        KBUILD_EXTRA_SYMBOLS="$kit/consys/Module.symvers $kit/kernel/clk/Module.symvers $kit/pwrap/Module.symvers" \
        modules
else
    grep -q ' U miel_consys_preflight_v2$' "$dir/symbols"
fi
