#!/bin/bash
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
boot=$(realpath -e "$2")
dir=$3
mode=$4
[[ $mode == native || $mode == guest || $mode == pwrap ]]
if [[ $mode == pwrap ]]; then
    mkdir "$dir"
    mkdir -p "$dir/src"
    (cd "$boot" && find pwrap consys scpsys sspm kernel wmt \
        -type f \( -name '*.h' -o -name '*.c' \) -exec cp --parents {} "$dir/src" \;)
    cp "$boot/view.h" "$dir/src/"
    cp "$lab/pulse393.h" "$lab/pulse393-api.h" "$dir/src/pwrap/"
    python3 - "$dir/src/pwrap/miel-pwrap.c" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text(encoding='utf-8')
old = '#include "native32.h"\n'
require = s.count(old) == 1
if not require:
    raise SystemExit('native32 include')
p.write_text(s.replace(old, old + '#include "pulse393.h"\n'), encoding='utf-8')
PY
    echo 'obj-m := miel-pwrap.o' >"$dir/src/pwrap/Makefile"
    make -s -C "$KDIR" M="$dir/src/pwrap" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
        W=1 KCFLAGS=-Werror modules
    cp "$dir/src/pwrap/miel-pwrap.ko" "$dir/miel-pwrap.ko"
    aarch64-linux-gnu-nm "$dir/miel-pwrap.ko" >"$dir/symbols"
    grep -q ' __ksymtab_miel_pwrap_vcn393_switch$' "$dir/symbols"
    exit 0
fi
mkdir "$dir"
cp "$base"/v343/native351/{board.h,slot-b.h} "$dir/"
cp "$boot/wmt/miel-wmt-memory.h" "$dir/"
cp "$boot/view.h" "$dir/"
mkdir -p "$dir/inc/scpsys" "$dir/inc/consys"
cp "$boot/view.h" "$dir/inc/view.h"
cp "$boot/scpsys/port.h" "$dir/inc/scpsys/port.h"
cp "$boot/consys/preflight.h" "$dir/inc/consys/preflight.h"
cp "$boot/sspm/layout.h" "$dir/"
cp "$boot/pwrap/miel-pwrap.h" "$dir/"
cp "$lab/pulse393.c" "$dir/"
cp "$lab/pulse393-api.h" "$dir/"
echo 'obj-m := pulse393.o' >"$dir/Makefile"
if [[ $mode == guest ]]; then
    cp "$lab/mock393.h" "$dir/"
    echo 'ccflags-y += -DVIRT393' >>"$dir/Makefile"
fi
extra="$boot/kernel/clk/Module.symvers $boot/pwrap/Module.symvers $boot/wmt/Module.symvers $boot/spm/Module.symvers"
if [[ -n ${PWRAP_SYMVERS:-} ]]; then extra="$extra $PWRAP_SYMVERS"; fi
make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
    KBUILD_EXTRA_SYMBOLS="$extra" modules
aarch64-linux-gnu-nm -u "$dir/pulse393.ko" >"$dir/symbols"
if [[ $mode == native ]]; then
    for sym in miel_pwrap_vcn393_switch miel_pwrap_snapshot miel_scpsys_snapshot \
               miel_wmt_memory_get regulator_get_optional regulator_get_voltage \
               regulator_is_enabled regulator_put \
               reset_control_acquire reset_control_status reset_control_release \
               reset_control_put; do
        grep -q " U $sym\$" "$dir/symbols"
    done
    if grep -E 'miel_vcn18_commit|regulator_enable|regulator_disable|clk_prepare|clk_disable|smccc|wlan|request_firmware|writel|readl|ioremap|mbox_' "$dir/symbols"; then
        exit 1
    fi
else
    if grep -E 'miel_pwrap|miel_scpsys|miel_wmt_memory_get|reset_control|regulator_|ioremap|writel|readl|smccc|wlan|request_firmware' "$dir/symbols"; then
        exit 1
    fi
fi
