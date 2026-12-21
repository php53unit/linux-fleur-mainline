#!/bin/bash
# Виртуальный PCI watchdog. Тестовый ELF никогда не добавляется в boot.img.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
[[ -d "$out" && -z $(ls -A "$out") ]]
python3 -B "$lab/watchdog372.py" "$4" "$3" "$KDIR"
python3 -B "$lab/watchdog374.py" "$2" "$3" "$KDIR"
cd "$out"
for mode in 0 1 2; do
    aarch64-linux-gnu-gcc -O2 -nostdlib -static -ffreestanding -fno-stack-protector \
        -Wl,-Ttext=0x40080000 -DMODE="$mode" "$lab/stall374.c" -o "$mode.elf"
    rc=0
    timeout -k 2 4 qemu-system-aarch64 -L "$QEMU_SHARE" -machine virt -cpu cortex-a55 \
        -accel tcg -smp 1 -nodefaults -display none -nic none -monitor none \
        -serial "file:$mode.uart" -qmp stdio -device i6300esb,addr=1 \
        -action watchdog=reset -no-reboot -kernel "$mode.elf" \
        <<<'{"execute":"qmp_capabilities"}' >"$mode.log" 2>&1 || rc=$?
    test "$(cat "$mode.uart")" = "$mode"
    if [[ $mode == 1 ]]; then
        test "$rc" = 0
        grep -q '"event": "WATCHDOG".*"action": "reset"' "$mode.log"
        grep -q 'guest-reset' "$mode.log"
    else
        test "$rc" = 124
        if grep -E 'WATCHDOG|guest-reset' "$mode.log"; then exit 1; fi
    fi
    echo "V374_OK mode=$mode rc=$rc"
done
echo QEMU_V374_OK
