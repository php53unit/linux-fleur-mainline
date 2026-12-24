#!/bin/bash
# Только QEMU virt без USB, накопителей и передачи устройств хоста.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
bash "$lab/run371.sh" "$@"
python3 -B "$lab/watchdog372.py" "$5" "$4" "$KDIR"
cd "$out"
printf 'file /test372 %s/test372 0700 0 0\n' "$lab" >extra372.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra372.list | gzip -n >extra372.gz
cat ram344.gz extra372.gz >vm372.gz
for delay in 1 0; do
    log=panic372-$delay.log
    rc=0
    # -no-reboot завершает QEMU при запросе сброса. Тайм-аут хоста проверяем отдельно.
    timeout -k 3 40 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -no-reboot -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb -initrd vm372.gz \
        -append "console=ttyAMA0 panic=$delay watchdog.open_timeout=0 mem=8192M rdinit=/test372" >"$log" 2>&1 || rc=$?
    grep -q "V372_VIRT panic=$delay watchdog=absent" "$log"
    grep -q 'Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000000' "$log"
    if grep -E 'V372_WRONG_GUEST|BUG:|WARNING: CPU|Oops:' "$log"; then exit 1; fi
    if [[ $delay == 1 ]]; then
        test "$rc" = 0
        grep -q 'Rebooting in 1 seconds' "$log"
    else
        test "$rc" = 124
        grep -q 'end Kernel panic' "$log"
        if grep -q 'Rebooting in' "$log"; then exit 1; fi
    fi
    echo "V372_PANIC_OK delay=$delay host_rc=$rc"
done
echo QEMU_V372_OK
