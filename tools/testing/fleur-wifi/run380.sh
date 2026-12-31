#!/bin/bash
# В госте только ядро v378, BusyBox и тестовый модуль без драйверов телефона.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$5")
base=$(realpath -e "$4")/v343
[[ -d "$out" && -z $(ls -A "$out") ]]
mkdir "$out/baseline"
bash "$lab/run379.sh" "$1" "$2" "$3" "$base/vm/virt.dtb" "$out/baseline"
python3 -B "$lab/source380.py" "$REFS/mtk.tar.gz" "$1"
cd "$out"
mkdir -p emi link332/consys
cp "$base/emi/scpsys333.inc" emi/
echo '7c4022853cf1e10700184105dbee5372313788e5589de721d93c6ace1ff8f5eb  emi/scpsys333.inc' | sha256sum -c -
cp "$base/link332/consys/miel-consys.h" link332/consys/
cp "$lab/probe380.c" emi/
echo 'obj-m := probe380.o' >emi/Makefile
make -s -C "$KDIR" M="$out/emi" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
aarch64-linux-gnu-nm -u emi/probe380.ko >symbols
if grep -E 'smccc|ioremap|regulator_|clk_|dma_|wlan|emimpu' symbols; then exit 1; fi
cat >guest.list <<LIST
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
dir /proc 0755 0 0
dir /sys 0755 0 0
dir /bin 0755 0 0
file /bin/busybox $BUSYBOX 0755 0 0
slink /bin/sh busybox 0777 0 0
file /init $lab/test380 0700 0 0
file /probe380.ko $out/emi/probe380.ko 0600 0 0
LIST
"$KDIR/usr/gen_init_cpio" -t 1797379200 guest.list | gzip -n >guest.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel baseline/Image -machine virt,gic-version=3 -dtb "$base/vm/virt.dtb" -initrd guest.gz \
    -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/init' >guest.log 2>&1
grep 'V380_MODEL denied=63 isolated=restored full=exposed faults=5' guest.log
grep V380_GUEST_OK guest.log
grep -q 'reboot: Power down' guest.log
if grep -E 'V380_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest.log; then exit 1; fi
echo QEMU_V380_OK
