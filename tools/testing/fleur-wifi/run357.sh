#!/bin/bash
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
lk=$(realpath -e "$4")
bash "$lab/run356.sh" "$@"
cd "$out"
python3 -B "$lab/lk357.py" "$lk"
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror "$lab/model357.c" -o model357
cat >extra357.list <<EOF2
file /test357 $lab/test357 0700 0 0
file /model357 $out/model357 0700 0 0
file /dt357 $out/miel356.dtb 0400 0 0
EOF2
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra357.list | gzip -n >extra357.gz
cat ram344.gz extra357.gz >vm357.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm357.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test357' >vm357.log 2>&1
grep V357_MODEL_OK vm357.log
grep -q 'reboot: Power down' vm357.log
if grep -E 'V357_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' vm357.log; then exit 1; fi
echo QEMU_V357_OK
