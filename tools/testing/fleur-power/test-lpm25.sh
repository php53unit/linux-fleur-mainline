#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Отдельный гость без дисков, USB и сети. Запросы сна запрещены вне pm_test.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
k=$(realpath -e "$1")
bb=$(realpath -e "$2")
out=$(realpath -m "$3")
q=${QEMU:-qemu-system-aarch64}
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
mkdir "$out"
cd "$out"
mkdir -p root/{bin,proc,sys,dev}
cp "$lab/test-lpm25.c" "$lab/../../../drivers/soc/mediatek/"miel-lpm-{flow,sspm}.h \
   "$lab/../../../drivers/tty/serial/8250/miel-uart-tx.h" .
echo 'obj-m := test-lpm25.o' > Makefile
make -s -C "$k" M="$out" W=1 KCFLAGS=-Werror modules
cp test-lpm25.ko root/
install -m755 "$bb" root/bin/busybox
cat >root/init <<'INIT'
#!/bin/busybox sh
b=/bin/busybox
fail() { $b poweroff -f; exit 1; }
$b mount -t devtmpfs devtmpfs /dev || fail
$b mount -t proc proc /proc || fail
$b mount -t sysfs sysfs /sys || fail
$b grep -aq linux,dummy-virt /proc/device-tree/compatible || fail
cd /sys/power || fail
test "$($b cat mem_sleep)" = '[s2idle]' || fail
test "$($b cat /sys/devices/system/cpu/online)" = 0-7 || fail
$b dmesg | $b grep -q 'miel-lpm: UART tag' && fail
echo platform >pm_test || fail
$b grep -Fq '[platform]' pm_test || fail
echo freeze >state || fail
test "$($b cat suspend_stats/success)" = 1 || fail
echo none >pm_test || fail
$b insmod /test-lpm25.ko || fail
test "$($b cat /sys/devices/system/cpu/online)" = 0-7 || fail
$b dmesg | $b grep -Eq 'BUG:|WARNING:|Oops:|Kernel panic' && fail
$b reboot -f
INIT
chmod 755 root/init
(cd root; find . -print0 | cpio -0 -o --quiet -H newc | gzip -n >../init.gz)
args=(-cpu cortex-a76 -smp 8 -m 1024 -nic none -display none -monitor none -no-reboot)
"$q" -machine virt,dumpdtb=virt.dtb "${args[@]}" -serial null
dtc="$k/scripts/dtc/dtc"
"$dtc" -q -I dtb -O dts -o virt.dts virt.dtb
cat >>virt.dts <<'DTS'
/ {
    fleur,pm25-uart-test;
    pl011@9000000 { status = "disabled"; };
};
DTS
"$dtc" -q -I dts -O dtb -o trace.dtb virt.dts
echo '{"execute":"qmp_capabilities"}' |
timeout 90 "$q" -machine virt "${args[@]}" -dtb trace.dtb \
    -kernel "$k/arch/arm64/boot/Image" -initrd init.gz \
    -serial file:lpm.bin -qmp stdio \
    -append 'console=null rdinit=/init panic=0 suspend.pm_test_delay=1 miel_lpm.enable=1 miel_lpm.uart=1 androidboot.slot_suffix=_a' >lpm.qmp
grep -Eq '"event": "SHUTDOWN".*"guest": true, "reason": "guest-reset"' lpm.qmp
test "$(wc -c <lpm.bin)" = 288
python3 -IB "$lab/test-lpm25.py" lpm.bin
echo 'Miel MT6781 QEMU checks passed'
