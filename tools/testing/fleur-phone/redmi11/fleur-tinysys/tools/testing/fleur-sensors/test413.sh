#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
kernel=$(realpath -e "$1")
busy=$(realpath -e "$2")
ref=$(realpath -e "$3")
out=$(realpath -m "$4")
mkdir "$out"
mkdir -p "$out/mod" "$out/root"/{bin,dev,sys,proc}
"$here/stock413.sh" "$ref" "$out/abi"
cp "$out/abi/stock-arm" "$out/abi/fixture.h" "$out/root/"
cp "$out/abi/fixture.h" "$here/model413.c" "$here/nano413.h" "$here/nano415.h" "$out/mod/"
echo 'obj-m := model413.o' >"$out/mod/Makefile"
make -s -C "$kernel" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- M="$out/mod" \
    LOCALVERSION= KCFLAGS=-Werror W=1 modules
cp "$out/mod/model413.ko" "$out/root/"
cp "$busy" "$out/root/bin/busybox"
cat >"$out/root/init" <<'INIT'
#!/bin/busybox sh
b=/bin/busybox
fail() { echo NANO413_FAILED; $b poweroff -f; exit 1; }
$b mount -t devtmpfs devtmpfs /dev || fail
$b mount -t proc proc /proc || fail
$b mount -t sysfs sysfs /sys || fail
/stock-arm > /arm.h && $b cmp /arm.h /fixture.h || fail
echo NANO413_ARM_ABI_OK
d=/sys/bus/iio/devices/iio:device0
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 24 25 26 27 28 29 30 33 34 35 36 37; do
    if $b insmod /model413.ko fault="$n"; then fail; fi
    test ! -e "$d" || fail
done
for success in 0 23 31 32; do
$b insmod /model413.ko fault="$success" || fail
for f in name in_accel_x_raw in_accel_y_raw in_accel_z_raw in_accel_scale; do
    echo "NANO413 $f=$($b cat "$d/$f")"
done
test "$($b cat "$d/name")" = model-imu || fail
x=-125
if test "$success" = 32; then x=412; fi
test "$($b cat "$d/in_accel_x_raw")" = "$x" || fail
test "$($b cat "$d/in_accel_y_raw")" = 250 || fail
test "$($b cat "$d/in_accel_z_raw")" = 9807 || fail
test "$($b cat "$d/in_accel_scale")" = 0.001000 || fail
$b rmmod model413 || fail
test ! -e "$d" || fail
done
echo NANO413_IIO_OK
$b poweroff -f
INIT
chmod 755 "$out/root/init"
(cd "$out/root" && find . -print0 | cpio --null -o -H newc --quiet | gzip -n > "$out/init.gz")
timeout 70 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a76 -smp 2 -m 768 -nic none -nographic \
  -monitor none -no-reboot -kernel "$kernel/arch/arm64/boot/Image" -initrd "$out/init.gz" \
  -append 'console=ttyAMA0 rdinit=/init panic=-1' > "$out/log" 2>&1
grep -E 'NANO413|insmod:|not found' "$out/log" | tail -22
! grep -Eq 'BUG:|WARNING:|Internal error|Call trace:|Kernel panic|NANO413_FAILED' "$out/log" || exit 1
grep -q NANO413_IIO_OK "$out/log"
for pair in 1:-112 2:-110 3:-71 4:-121 5:-90 6:-34 7:-34 8:-34 9:-34 10:-13 11:-13 12:-13 13:-13 14:-13 \
            15:-71 16:-71 17:-11 18:-11 19:-121 20:-116 21:-74 22:-121 24:-121 25:-34 26:-34 27:-116 28:-61 29:-34 30:-61 \
            33:-71 34:-90 35:-34 36:-90 37:-71; do
    grep -q "NANO413_REJECT fault=${pair%:*} err=${pair#*:}" "$out/log"
done
