#!/bin/bash
# Используем артефакты v364 без подключения дисков к гостю.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
lk=$(realpath -e "$2")
image=$(realpath -e "$3")
memory=$(realpath -e "$4")
stock=$(realpath -e "$5")
bash "$lab/run365.sh" "$out" "$lk" "$image" "$memory"
cd "$out"
python3 -B "$lab/lk366.py" "$lk" "$image" "$stock"
dash -n test366
printf 'file /test366 %s/test366 0700 0 0\n' "$out" >extra366.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra366.list | gzip -n >extra366.gz
cat ram344.gz extra366.gz >vm366.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -no-reboot -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm366.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test366' >guest366.log 2>&1
grep V366_OK guest366.log
grep -q 'reboot: Power down' guest366.log
if grep -E 'V366_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest366.log; then exit 1; fi
echo QEMU_V366_OK
