#!/bin/bash
# Верхняя часть RAM QEMU за mem=8192M используется как макет MMIO.
set -euo pipefail
cp v343/vm/virt.dtb wdt375.dtb
node=/toprgu@240007000
fdtput -c wdt375.dtb "$node"
fdtput -ts wdt375.dtb "$node" compatible mediatek,mt6785-wdt
fdtput -tx wdt375.dtb "$node" reg 2 40007000 0 1000
fdtput -ti wdt375.dtb "$node" timeout-sec 30
run_guest() {
    local log=$1 mode=$2 length=$3
    timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image344 -machine virt,gic-version=3 -dtb wdt375.dtb -initrd vm344.gz \
        -device loader,addr=0x240007000,data="$mode",data-len=4 \
        -device loader,addr=0x240007004,data="$length",data-len=4 \
        -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test344 androidboot.slot_suffix=_b' >"$log" 2>&1
    grep -q V344_B_OK "$log"
    grep -q 'reboot: Power down' "$log"
    if grep -E 'V344_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' "$log"; then exit 1; fi
    grep -q 'mtk-wdt 240007000.toprgu: Watchdog enabled' "$log"
}

# Наличие совместимого TOPRGU без признака Miel не разрешает публикацию.
run_guest generic375.log 0 0x12345678
grep -q 'MIEL375 .*wdt_mode=unknown wdt_length=unknown ' generic375.log
fdtput wdt375.dtb "$node" xiaomi,miel-v21-conn-reset
run_guest zero375.log 0 0
grep -q 'MIEL375 .*wdt_mode=00000000 wdt_length=00000000 ' zero375.log
run_guest wdt375.log 1 0x12345678
grep 'MIEL375 .*wdt_mode=00000001 wdt_length=12345678 ' wdt375.log
