#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Консоли нет. Единственный последовательный порт пишет в файл на ПК.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
k=$(realpath -e "$1")
bb=$(realpath -e "$2")
out=$(realpath -m "$3")
q=${QEMU:-qemu-system-aarch64}
profile=${4:-fixed}
[[ $profile == fixed || $profile == control ]]
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
mkdir "$out"
cd "$out"
mkdir -p root/{bin,proc,sys,dev}
cp "$lab/test-psci25.c" "$lab/../../../drivers/soc/mediatek/miel-rr.h" .
echo 'obj-m := test-psci25.o' > Makefile
make -s -C "$k" M="$out" W=1 KCFLAGS=-Werror modules
cp test-psci25.ko root/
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
case "$pm25_case" in
    reset) opt=reset=1;;
    resume_reset) opt=reset=2;;
    reject) opt=reject=1;;
    return) opt=;;
    *) fail;;
esac
test -r /sys/bus/platform/devices/10007000.toprgu/miel_boot_wdt && fail
test -r /sys/bus/platform/devices/7ff00000.toprgu/miel_boot_wdt || fail
$b insmod /test-psci25.ko $opt control="$pm25_control" || fail
test -r /sys/module/test_psci25/parameters/reset || fail
echo deep >mem_sleep || fail
$b grep -Fq '[deep]' mem_sleep || fail
$b grep -Fq '[none]' pm_test || fail
echo 1 >pm_debug_messages || fail
if echo mem >state; then
    test "$pm25_case" = return || fail
    test "$($b cat suspend_stats/success)" = 1 || fail
else
    test "$pm25_case" = reject || fail
    test "$($b cat suspend_stats/last_failed_errno)" = -95 || fail
fi
test "$($b cat /sys/devices/system/cpu/online)" = 0-7 || fail
$b dmesg | $b grep -q 'PM25 platform enter' || fail
$b dmesg | $b grep -q 'PM: suspend exit' || fail
# В успешных сценариях дополнительный признак полной проверки в госте.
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
    fleur,wdt25-test;
    toprgu@7ff00000 {
        compatible = "mediatek,mt6785-wdt";
        reg = <0 0x7ff00000 0 0x1000>;
        #reset-cells = <1>;
        xiaomi,miel-v21-conn-reset;
    };
    pl011@9000000 { status = "disabled"; };
};
DTS
"$dtc" -q -I dts -O dtb -o trace.dtb virt.dts
control=0
if [[ $profile == control ]]; then control=1; fi
for c in reset resume_reset reject return; do
    # QMP отличает сброс гостя от аварии QEMU и выхода через fail.
    echo '{"execute":"qmp_capabilities"}' |
    timeout 70 "$q" -machine virt "${args[@]}" -dtb trace.dtb \
        -kernel "$k/arch/arm64/boot/Image" -initrd init.gz \
        -device loader,addr=0x7ff00000,data=0x5d,data-len=4 \
        -device loader,addr=0x7ff00004,data=0xf000,data-len=4 \
        -serial "file:$c.bin" -qmp stdio \
        -append "console=null rdinit=/init panic=0 mem=1023M mtk_wdt.timeout=30 pm25_case=$c pm25_control=$control" >"$c.qmp"
    grep -Eq '"event": "SHUTDOWN".*"guest": true, "reason": "guest-reset"' "$c.qmp"
    python3 -IB "$lab/pm25_record.py" serial "$c.bin" b731 "$c"
done
python3 -IB "$lab/test-pm25-record.py" "$out"
