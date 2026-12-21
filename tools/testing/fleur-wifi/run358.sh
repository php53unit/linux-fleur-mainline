#!/bin/bash
# Проверяем только файлы ПК. Образ LK в виртуальную машину не передаём.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$2")
out=$(realpath -e "$3")
lk=$(realpath -e "$4")
bash "$lab/run357.sh" "$@"
cd "$out"
python3 -B "$lab/lk358.py" "$lk" "$base/boot-b-v351-wifi.img"
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror "$lab/model358.c" -o model358
cat >extra358.list <<EOF2
file /test358 $lab/test358 0700 0 0
file /model358 $out/model358 0700 0 0
file /layout358 $out/layout358 0400 0 0
EOF2
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra358.list | gzip -n >extra358.gz
cat ram344.gz extra358.gz >vm358.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm358.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test358' >vm358.log 2>&1
grep V358_MODEL_OK vm358.log
grep -q 'reboot: Power down' vm358.log
if grep -E 'V358_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' vm358.log; then exit 1; fi
echo QEMU_V358_OK
