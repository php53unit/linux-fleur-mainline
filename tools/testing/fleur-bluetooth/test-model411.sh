#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Запускает тот же транспорт HCI с моделью BTIF в ARM64 QEMU.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
kdir=$(realpath -e "${1:?каталог собранного ARM64 ядра}")
busybox=$(realpath -e "${2:?статический ARM64 BusyBox}")
qemu=${3:-qemu-system-aarch64}
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir -p "$out/mod" "$out/root"/{bin,dev,proc,sys}
cp "$lab"/{mock-kernel411.c,bt411.inc,stp411.h} "$out/mod/"
cp "$lab/../fleur-lte/pwrap-base/pwrap/miel-pwrap.h" "$out/mod/"
echo 'obj-m := mock-kernel411.o' > "$out/mod/Makefile"
make -s -C "$kdir" M="$out/mod" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION= \
    W=1 KCFLAGS=-Werror modules
cp "$out/mod/mock-kernel411.ko" "$out/root/"
cp "$busybox" "$out/root/bin/busybox"
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror \
    "$lab/check-up411.c" -o "$out/root/check-up"
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror \
    "$lab/check-scan411.c" -o "$out/root/check-scan"
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
B=/bin/busybox
fail() { echo MIEL_BT_MODEL_FAIL; $B poweroff -f; exit 1; }
$B mount -t devtmpfs devtmpfs /dev || fail
$B mount -t proc proc /proc || fail
$B mount -t sysfs sysfs /sys || fail
$B insmod /mock-kernel411.ko || fail
/check-up || fail
/check-scan || fail
test "$($B cat /sys/module/mock_kernel411/parameters/mock_reset)" -gt 0 || fail
test "$($B cat /sys/module/mock_kernel411/parameters/mock_frag)" -gt 0 || fail
test "$($B cat /sys/module/mock_kernel411/parameters/mock_page2)" -gt 0 || fail
test "$($B cat /sys/module/mock_kernel411/parameters/bt411_state)" = registered || fail
$B rmmod mock_kernel411 || fail
$B insmod /mock-kernel411.ko fault_crc=1 || fail
for i in $($B seq 1 10); do
    test "$($B cat /sys/module/mock_kernel411/parameters/bt411_state)" = transport:-74 && break
    $B sleep 1
done
test "$($B cat /sys/module/mock_kernel411/parameters/bt411_state)" = transport:-74 || fail
$B rmmod mock_kernel411 || fail
echo MIEL_BT_MODEL_OK
$B poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root" && find . -print0 | cpio --null -o --format=newc 2>/dev/null | gzip -n > "$out/init.gz")
timeout 120 "$qemu" -machine virt -cpu cortex-a53 -smp 2 -m 512 -nodefaults \
    -nic none -nographic -serial stdio -monitor none -no-reboot \
    -kernel "$kdir/arch/arm64/boot/Image" -initrd "$out/init.gz" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1' > "$out/log" 2>&1 || {
    cat "$out/log"; exit 1;
}
if grep -Eq 'BUG:|WARNING:|Internal error|refcount_t:|Call trace:' "$out/log" ||
   ! grep -q MIEL_BT_MODEL_OK "$out/log"; then
    cat "$out/log"; exit 1
fi
grep MIEL_BT_MODEL_OK "$out/log"
