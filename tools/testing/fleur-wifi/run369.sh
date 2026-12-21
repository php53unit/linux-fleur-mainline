#!/bin/bash
# Архивы анализируем на ПК, в госте только модель состояния слотов.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
python3 -B "$lab/avb369.py" "$5" "$6" "$7" "$4"
bash "$lab/run368.sh" "$1" "$2" "$3" "$4"
cd "$out"
cat >extra369.list <<EOF2
file /test369 $lab/test369 0700 0 0
file /slots369 $lab/slots369.sh 0700 0 0
EOF2
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra369.list | gzip -n >extra369.gz
cat ram344.gz extra369.gz >vm369.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -no-reboot -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm369.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test369' >guest369.log 2>&1
grep V369_SLOTS_OK guest369.log
grep -q 'reboot: Power down' guest369.log
if grep -E 'V369_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest369.log; then exit 1; fi
echo QEMU_V369_OK
