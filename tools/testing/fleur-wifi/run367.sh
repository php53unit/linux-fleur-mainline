#!/bin/bash
# После v364 используем отдельный каталог для образа и виртуальной машины.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
lk=$(realpath -e "$2")
image=$(realpath -e "$3")
bash "$lab/run366.sh" "$@"
mkdir "$out/v367"
cd "$out/v367"
python3 -B "$lab/image367.py" "$lk" "$image"
sha256sum -c SHA256SUMS
dash -n test367
printf 'file /test367 %s/test367 0700 0 0\n' "$PWD" >extra367.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra367.list | gzip -n >extra367.gz
cat ram344.gz extra367.gz >vm367.gz
cp -r ../v343 ../once351 .
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -no-reboot -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm367.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test367' >guest367.log 2>&1
grep V367_OK guest367.log
grep -q 'reboot: Power down' guest367.log
if grep -E 'V365_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest367.log; then exit 1; fi
bash "$lab/check344.sh" "$PWD" 351
sha256sum -c SHA256SUMS
echo QEMU_V367_OK
