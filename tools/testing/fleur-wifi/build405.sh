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
    cp "$lab/pulse393.h" "$lab/pulse393-api.h" \
       "$lab/rails401.h" "$lab/rails401-api.h" "$dir/src/pwrap/"
    python3 - "$dir/src/pwrap/miel-pwrap.c" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text(encoding='utf-8')
old = '#include "native32.h"\n'
require = s.count(old) == 1
if not require:
    raise SystemExit('native32 include')
new = old + '#include "pulse393.h"\n#include "rails401.h"\n'
p.write_text(s.replace(old, new), encoding='utf-8')
PY
    echo 'obj-m := miel-pwrap.o' >"$dir/src/pwrap/Makefile"
    make -s -C "$KDIR" M="$dir/src/pwrap" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
        W=1 KCFLAGS=-Werror modules
    cp "$dir/src/pwrap/miel-pwrap.ko" "$dir/miel-pwrap.ko"
    aarch64-linux-gnu-nm "$dir/miel-pwrap.ko" >"$dir/symbols"
    grep -q ' __ksymtab_miel_pwrap_vcn393_switch$' "$dir/symbols"
    grep -q ' __ksymtab_miel_pwrap_vcn33_switch$' "$dir/symbols"
    grep -q ' __ksymtab_miel_pwrap_vcn28_switch$' "$dir/symbols"
    grep -q ' __ksymtab_miel_pwrap_rails401_profile$' "$dir/symbols"
    exit 0
fi
mkdir "$dir"
cp "$base"/v343/native351/{board.h,slot-b.h} "$dir/"
cp "$boot/view.h" "$dir/"
cp "$boot/sspm/layout.h" "$dir/"
cp "$boot/pwrap/miel-pwrap.h" "$dir/"
cp "$boot/wmt/miel-wmt-memory.h" "$dir/"
cp "$lab/pulse393-api.h" "$lab/rails401-api.h" "$dir/"
cp "$lab/conn405.c" "$dir/"
if [[ ${CONN_LIVE406:-0} == 1 ]]; then
    cp "$lab"/{gen4m-live406.h,rom-live406.h,axi-snapshot406.h} "$dir/"
    python3 -B "$lab/patch-conn406.py" "$dir/conn405.c"
fi
echo 'obj-m := conn405.o' >"$dir/Makefile"
if [[ $mode == guest ]]; then
    cp "$lab/mock405.h" "$dir/"
    echo 'ccflags-y += -DVIRT405' >>"$dir/Makefile"
fi
extra="$boot/kernel/clk/Module.symvers $boot/wmt/Module.symvers"
if [[ $mode == native ]]; then
    [[ -n ${PWRAP_SYMVERS:-} ]]
    extra="$extra $PWRAP_SYMVERS"
fi
make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
    KBUILD_EXTRA_SYMBOLS="$extra" modules
aarch64-linux-gnu-nm -u "$dir/conn405.ko" >"$dir/symbols"
if [[ $mode == native ]]; then
    for sym in miel_infra_view_begin miel_pwrap_snapshot miel_pwrap_vcn393_switch \
               miel_pwrap_vcn33_switch miel_pwrap_vcn28_switch \
               miel_pwrap_rails401_profile miel_wmt_memory_get \
               request_firmware release_firmware sha256 \
               regulator_get_optional regulator_get_voltage regulator_is_enabled \
               regulator_put reset_control_acquire reset_control_release \
               reset_control_assert reset_control_deassert \
               reset_control_status reset_control_put; do
        grep -q " U $sym\$" "$dir/symbols"
    done
    if grep -E 'miel_vcn18_commit|regulator_enable|regulator_disable|clk_prepare|clk_disable|smccc|wlan' "$dir/symbols"; then
        exit 1
    fi
else
    if grep -E 'miel_infra|miel_pwrap|miel_scpsys|miel_wmt|reset_control|regulator_|ioremap|writel|readl|smccc|wlan|request_firmware' "$dir/symbols"; then
        exit 1
    fi
fi
