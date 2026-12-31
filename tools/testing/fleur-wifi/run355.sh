#!/bin/bash
# Только файлы ПК и QEMU. Без подключения USB и накопителей.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
lk=$(realpath -e "$4")
base=$(realpath -e "$2")
bash "$lab/run352.sh" "$1" "$base" "$out"
cd "$out"
# Запускаем исходный init с параметром B на чужой плате без тестового overlay.
rc=0
timeout -k 3 20 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd ram344.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/init androidboot.slot_suffix=_b' >ram355.log 2>&1 || rc=$?
test "$rc" = 124
grep -q 'MIEL-SD RAM_FALLBACK' ram355.log
grep -q 'MIEL-USB INIT' ram355.log
if grep -E 'MIEL344|MIEL-WMT|MIEL351 NO_REPORT|FLEUR340|Kernel panic|BUG:|Oops:|Call trace:' ram355.log; then exit 1; fi
python3 -B "$lab/lk355.py" "$lk" "$base/boot-b-v351-wifi.img"
echo QEMU_V355_OK
