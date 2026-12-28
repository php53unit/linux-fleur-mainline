#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
image=$(realpath -e "$1/arch/arm64/boot/Image")
busy=$(realpath -e "$2")
out=$(realpath -m "$3")
q=${QEMU:-qemu-system-aarch64}
mkdir "$out"
cd "$out"
mkdir -p root/{bin,sys,dev,proc,tmp}
install -m755 "$busy" root/bin/busybox
install -m755 "$lab/hotplug25.sh" root/check
flags=(-O2 -Wall -Wextra -Werror -I"$lab/../../../drivers/soc/mediatek" "$lab/test-sip25.c")
gcc "${flags[@]}" -o check-host
./check-host
aarch64-linux-gnu-gcc -static "${flags[@]}" -o root/check-arm
cat >root/init <<'INIT'
#!/bin/busybox sh
b=/bin/busybox
fail() { echo "HOT25_FAIL $1"; $b poweroff -f; exit 1; }
test "$$" = 1 || exit 1
$b mount -t devtmpfs devtmpfs /dev || fail dev
$b mount -t proc proc /proc || fail proc
$b mount -t sysfs sysfs /sys || fail sys
$b --install -s /bin
export PATH=/bin
/check-arm || fail sip
$b sh /check miel single x && fail wrong_board
$b sh /check virt single || fail first
$b sh /check virt abort
test "$?" = 42 || fail abort
grep -qx 'RESTORE 7 0-7' /tmp/pm25-abort.log || fail restore
$b sh /check virt pair || fail second
test "$(cat /sys/devices/system/cpu/online)" = 0-7 || fail cpus
test "$(cat /sys/power/suspend_stats/success)" = 0 || fail sleep
echo HOT25_OK
$b poweroff -f
INIT
chmod 755 root/init
(cd root; find . -print0 | cpio --quiet --null -o -H newc | gzip -n >../init.gz)
timeout 80 "$q" -machine virt -cpu cortex-a76 -smp 8 -m 1024 \
    -nic none -nographic -monitor none -no-reboot -kernel "$image" -initrd init.gz \
    -append 'console=ttyAMA0 rdinit=/init panic=-1' >hotplug.log 2>&1 || { tail -22 hotplug.log;exit 1; }
grep -E '^(BEFORE|AFTER|PASS|RESTORE|HOT25|SIP25)' hotplug.log
if grep -Eq 'WARNING: CPU|BUG:|Kernel panic|Call trace:|Oops:|HOT25_FAIL|miel-cpuhp:|PM: suspend entry' hotplug.log;then
    exit 1
fi
grep -q '^HOT25_OK' hotplug.log
