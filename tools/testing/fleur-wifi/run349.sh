#!/bin/bash
# Отдельный overlay оставляет образ v348 неизменным.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
out=$(realpath -e "$2")
[[ -d "$out" && -z $(ls -A "$out") ]]
cd "$out"
mkdir emi
python3 "$lab/source325.py" "$REFS/mtk.tar.gz"
python3 "$lab/source349.py" "$REFS"
(cd "$base" && sha256sum -c SHA256SUMS)
cp "$lab"/{gps-api343.h,gps348.h,model349.c} .
echo 'obj-m := model349.o' >Makefile
make -s -C "$KDIR" M="$out" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
cat >extra.list <<EOF2
file /test349 $lab/test349 0700 0 0
file /model349.ko $out/model349.ko 0600 0 0
file /guest348.ko $base/v343/guest348/miel-preflight343.ko 0600 0 0
file /once348 $base/once348 0700 0 0
EOF2
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra.list | gzip -n >extra.gz
cat "$base/ram344.gz" extra.gz >vm349.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel "$base/Image344" -machine virt,gic-version=3 -dtb "$base/v343/vm/virt.dtb" \
    -initrd vm349.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test349 androidboot.slot_suffix=_b' >vm.log 2>&1
grep -E 'V349_END|V340 cases=|V349_OK' vm.log
grep -q V349_OK vm.log
grep -q 'reboot: Power down' vm.log
if grep -E 'V349_ABORT|Unknown symbol|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:|wlan_drv_gen4m' vm.log; then exit 1; fi
echo QEMU_V349_OK
