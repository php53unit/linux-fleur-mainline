#!/bin/bash
# Архивы анализируем на ПК, в госте только модель состояния слотов.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
python3 -B "$lab/preloader371.py" "$8"
bash "$lab/run369.sh" "${@:1:7}"
cd "$out"
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror "$lab/model371.c" -o model371
cat >extra371.list <<EOF2
file /test371 $lab/test371 0700 0 0
file /model371 $out/model371 0700 0 0
EOF2
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra371.list | gzip -n >extra371.gz
cat ram344.gz extra371.gz >vm371.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -no-reboot -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm371.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test371' >guest371.log 2>&1
grep V371_SLOTS_OK guest371.log
grep -q 'reboot: Power down' guest371.log
if grep -E 'V371_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest371.log; then exit 1; fi
echo QEMU_V371_OK
