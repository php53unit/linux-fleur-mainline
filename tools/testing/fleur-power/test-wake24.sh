#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
k=$(realpath -e "$1")
busy=$(realpath -e "$2")
pack=$(realpath -e "$3")
out=$(realpath -m "$4")
q=${QEMU:-qemu-system-aarch64}
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
mkdir "$out"
cd "$out"
mkdir -p root/{dev,proc,sys,bin}
cp "$busy" root/bin/busybox
cp "$lab"/{test-wake24.c,wake24.h} .
echo 'obj-m := test-wake24.o' > Makefile
make -s -C "$k" M="$out" W=1 KCFLAGS=-Werror modules
cp test-wake24.ko root/
python3 -B - "$lab" "$pack" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from pack24 import boot, contents, make
pack = Path(sys.argv[2])
b = (pack/'fleur-v24-a.img').read_bytes()
k, r, d = boot.unpack(b)
assert b'cpuidle.off=0' in b[:576] and b'cpuidle.off=1' not in b[:576]
assert d == (pack/'miel.dtb').read_bytes()
fs = contents(r)
for n in ('init','miel-usb-clocks.ko','miel-pwrap.ko'):
    (Path('root')/('phone-' + n)).write_bytes(fs[n][1])
try:
    make(b, fs['miel-pwrap.ko'][1])
except ValueError:
    pass
else:
    sys.exit('wrong reference accepted')
PY
cat > root/init <<'INIT'
#!/bin/busybox sh
b=/bin/busybox
fail() { echo "V24_FAILED $1"; $b poweroff -f; exit 1; }
$b mount -t devtmpfs devtmpfs /dev || fail dev
$b mount -t sysfs sysfs /sys || fail sys
$b mount -t proc proc /proc || fail proc
$b sh -n /phone-init || fail init
$b insmod /phone-miel-usb-clocks.ko || fail clocks
if $b insmod /phone-miel-pwrap.ko power_key=1; then fail owner;fi
$b insmod /test-wake24.ko || fail test
cpu=/sys/devices/system/cpu
test "$($b cat /sys/module/cpuidle/parameters/off)" = 0 || fail off
test "$($b cat "$cpu/cpuidle/current_driver")" = psci_idle || fail psci
for n in 0 1;do
    s=$cpu/cpu$n/cpuidle/state1
    test "$($b cat "$s/disable")" = 1 || fail default
    echo 0 >"$s/disable" || fail enable
    $b sleep .5
    echo 1 >"$s/disable" || fail rollback
    test "$($b cat "$s/disable")" = 1 || fail rollback
    echo "V24_CPU$n idle=$($b cat "$s/usage") rejected=$($b cat "$s/rejected")"
done
echo V24_PSCI_TOGGLE_OK
$b poweroff -f
INIT
chmod +x root/init
(cd root;find . -print0 | cpio -0 -o --quiet -H newc|gzip -n > ../init.gz)
virt=(-cpu cortex-a76 -smp 2 -m 768 -nic none -nographic -no-reboot -monitor none)
timeout 15 "$q" -machine virt,dumpdtb=virt.dtb "${virt[@]}"
dtc -qqq -I dtb -O dts -o virt.dts virt.dtb
cat >>virt.dts <<'DT'
/ {
    cpus {
        idle-states {
            entry-method = "arm,psci";
            c1: cpuoff_l {
                compatible = "arm,idle-state";
                xiaomi,miel-idle-opt-in;
                arm,psci-suspend-param = <0x10001>;
                entry-latency-us = <50>;
                exit-latency-us = <100>;
                min-residency-us = <1600>;
                local-timer-stop;
            };
        };
        cpu@0 {cpu-idle-states = <&c1>;};
        cpu@1 {cpu-idle-states = <&c1>;};
    };
};
DT
dtc -qqq -I dts -O dtb -o psci.dtb virt.dts
timeout 45 "$q" -machine virt "${virt[@]}" -dtb psci.dtb -kernel "$pack/Image" \
    -initrd init.gz -append 'console=ttyAMA0 rdinit=/init panic=-1 cpuidle.off=0' > log 2>&1
grep -E 'V24_|[Pp][Ss][Cc][Ii].*idle' log |tail -15
if grep -Eq 'BUG:|WARNING:|Unknown symbol|Kernel panic|Call trace:|V24_FAIL' log; then exit 1;fi
for s in V24_EINT_OK V24_LK_OK V24_POWER_RTC_OK V24_RESTORE_OK V24_PSCI_TOGGLE_OK;do grep -q "$s" log;done
# Машина virt не реализует выключение ядра MT6781. На ней проверяем
# отдельно обработку отказа и разрешённый PSCI standby с работающим таймером.
grep -Eq 'V24_CPU[01] idle=0 rejected=[1-9]' log
sed -e 's/arm,psci-suspend-param = <0x10001>;/arm,psci-suspend-param = <0>;/' \
    -e '/local-timer-stop/d' virt.dts > standby.dts
dtc -qqq -I dts -O dtb -o standby.dtb standby.dts
timeout 45 "$q" -machine virt "${virt[@]}" -dtb standby.dtb -kernel "$pack/Image" \
    -initrd init.gz -append 'console=ttyAMA0 rdinit=/init panic=-1 cpuidle.off=0' >standby.log 2>&1
if grep -Eq 'BUG:|WARNING:|Kernel panic|Call trace:|V24_FAIL' standby.log;then exit 1;fi
for i in 0 1;do grep -E "V24_CPU$i idle=[1-9][0-9]* rejected=0" standby.log;done
grep V24_PSCI_TOGGLE_OK standby.log
echo V24_QEMU_OK
