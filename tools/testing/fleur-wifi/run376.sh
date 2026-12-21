#!/bin/bash
# Локальные архивы и QEMU без подключения USB и дисков.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
image=$(realpath -e "$2")
live=$(realpath -e "$3")
out=$(realpath -e "$4")
[[ -d "$out" && -z $(ls -A "$out") ]]
cd "$out"
python3 -B "$lab/source324.py" "$REFS/mtk.tar.gz"
python3 -B "$lab/source350.py" "$TEE321" 322
python3 -B "$lab/source376.py" "$REFS/mtk.tar.gz" "$image" "$live"
echo "ac954f7345a9d477d5f0b41a276096c6138f91a0efaa03983730d7ed2f578d2d  $base/v343/guest351/read.h" | sha256sum -c -
mkdir pwrap
cp "$base"/v343/pwrap/*.h pwrap/
for model in 0 1 2; do
    dir=$out/model$model
    mkdir "$dir"
    cp "$base/v343/guest351/"{read.h,board.h,board340.inc,slot-b.h,miel-wmt-memory.h} "$dir/"
    cp "$lab"/{lease342.h,context341.h,owner342.h,emi340.h,virt340.h,replay376.h} "$dir/"
    cp "$lab/miel-preflight339.c" "$dir/miel-observe351.c"
    printf 'obj-m := miel-observe351.o\nccflags-y += -DEMI340 -DEMI342 -DOBSERVE351 -DVIRT340 -DREPLAY376=%d\n' "$model" >"$dir/Makefile"
    make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
        KBUILD_EXTRA_SYMBOLS="$base/v343/emi/wmt.symvers" modules
    aarch64-linux-gnu-objdump -dr "$dir/miel-observe351.ko" >"$dir/dis"
    if grep -E '\s(smc|hvc)\s|smccc' "$dir/dis"; then exit 1; fi
    cat >extra.list <<LIST
file /test344 $lab/test344 0700 0 0
file /test351 $lab/test376 0700 0 0
file /guest351.ko $dir/miel-observe351.ko 0600 0 0
file /once351 $base/once351 0700 0 0
LIST
    "$KDIR/usr/gen_init_cpio" -t 1797379200 extra.list | gzip -n >extra.gz
    cat ram.gz extra.gz >vm.gz
    log="$dir/B.log"
    timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image -machine virt,gic-version=3 -dtb "$base/v343/vm/virt.dtb" -initrd vm.gz \
        -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test344 androidboot.slot_suffix=_b' >"$log" 2>&1
    grep "V376 model=$model " "$log"
    grep -q V376_REPORT_OK "$log"
    grep -q V344_B_OK "$log"
    grep -q 'reboot: Power down' "$log"
    if grep -E 'V344_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' "$log"; then exit 1; fi
done
python3 -B "$lab/compare376.py" "$live"
