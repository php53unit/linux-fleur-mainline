#!/bin/bash
# Только локальные файлы. Исходный init без тестовых добавок и без дисков.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
base=$(realpath -e "$2")
stock=$(realpath -e "$5")
bash "$lab/run358.sh" "$1" "$2" "$3" "$4" 363
cd "$out"
python3 -B "$lab/boot364.py" "$stock" "$base/boot-b-v351-wifi.img"
for mode in a mixed; do
    flags=androidboot.slot_suffix=_a
    if [[ $mode == mixed ]]; then flags="$flags androidboot.slot_suffix=_b"; fi
    rc=0
    timeout -k 3 20 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
        -initrd ram344.gz -append "console=ttyAMA0 panic=-1 mem=8192M rdinit=/init $flags" \
        >"$mode-364.log" 2>&1 || rc=$?
    # В резервном режиме init остаётся запущенным до остановки эмулятора.
    test "$rc" = 124
    grep -F 'Kernel command line:' "$mode-364.log" | grep -Fq "$flags"
    grep -q 'MIEL-SD RAM_FALLBACK' "$mode-364.log"
    grep -q 'MIEL-USB INIT' "$mode-364.log"
    grep -q 'MIEL351 NO_REPORT' "$mode-364.log"
    if grep -E 'MIEL344|MIEL-WMT|MIEL351 slot=|FLEUR340|Kernel panic|BUG:|Oops:|Call trace:' "$mode-364.log"; then exit 1; fi
    echo "V364_INIT_OK $mode RAM_FALLBACK"
done
echo QEMU_V364_OK
