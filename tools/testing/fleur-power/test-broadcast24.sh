#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# На Miel нет always-on у arch_timer, работает программный bc_hrtimer.
set -euo pipefail
source_dir=$(realpath -e "$1")
image=$(realpath -e "$2")
out=$(realpath -m "$3")
cd "$source_dir"
mkdir "$out"
cp -a root "$out/"
sed -e '/always-on;/d' -e 's/arm,psci-suspend-param = <0x10001>;/arm,psci-suspend-param = <0>;/' virt.dts > "$out/pair.dts"
cd "$out"
dtc -qqq -I dts -O dtb -o pair.dtb pair.dts
sed -i '/^for n in 0 1;do/,$d' root/init
cat >>root/init <<'INIT'
test "$($b cat /sys/devices/system/clockevents/broadcast/current_device)" = bc_hrtimer || fail timer
left=$cpu/cpu0/cpuidle/state1
right=$cpu/cpu1/cpuidle/state1
echo 0 >"$left/disable" || fail first
$b sleep .5
echo "V24_SINGLE idle=$($b cat "$left/usage") rejected=$($b cat "$left/rejected")"
echo 0 >"$right/disable" || fail second
for i in 1 2 3 4 5 6 7 8;do
    $b sleep .2
done
for n in 0 1;do
    d=$cpu/cpu$n/cpuidle/state1
    echo 1 >"$d/disable" || fail stop
    echo "V24_PAIR$n idle=$($b cat "$d/usage") rejected=$($b cat "$d/rejected")"
done
$b poweroff -f
INIT
(cd root;find . -print0|cpio -0 -o --quiet -H newc|gzip -n >../init.gz)
timeout 70 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a76 -smp 2 -m 768 \
    -nic none -nographic -monitor none -no-reboot -dtb pair.dtb -kernel "$image" \
    -initrd init.gz -append 'console=ttyAMA0 rdinit=/init panic=-1 cpuidle.off=0' > log 2>&1
grep V24_ log
if grep -Eq 'BUG:|WARNING:|Kernel panic|Call trace:|V24_FAIL' log;then exit 1;fi
grep -q 'V24_SINGLE idle=0 rejected=0' log
grep -Eq 'V24_PAIR[01] idle=[1-9][0-9]* rejected=0' log
for n in 0 1;do grep -Eq "V24_PAIR$n idle=[0-9]+ rejected=0" log;done
echo V24_TIMER_PAIR_OK
