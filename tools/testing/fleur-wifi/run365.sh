#!/bin/bash
# Используем артефакты v364 без подключения дисков к гостю.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
lk=$(realpath -e "$2")
image=$(realpath -e "$3")
memory=$(realpath -e "$4")
cd "$out"
python3 -B "$lab/lk365.py" "$lk" "$image" "$memory"
dash -n test365
printf 'file /test365 %s/test365 0700 0 0\n' "$out" >extra365.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra365.list | gzip -n >extra365.gz
cat ram344.gz extra365.gz >vm365.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -no-reboot -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm365.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test365' >guest365.log 2>&1
grep V365_OK guest365.log
grep -q 'reboot: Power down' guest365.log
if grep -E 'V365_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest365.log; then exit 1; fi
echo QEMU_V365_OK
