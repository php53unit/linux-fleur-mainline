#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Никаких дисков или устройств телефона в виртуальной машине.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
kernel=$(realpath -e "$1")
busy=$(realpath -e "$2")
ref=$(realpath -e "$3")
package=$(realpath -e "$4")
out=$(realpath -m "$5")
mkdir "$out"
mkdir -p "$out/mod" "$out/root"/{bin,dev,sys,proc}
"$src/stock413.sh" "$ref" "$out/abi"
compile() {
    "$@" -I"$out/abi" -I"$ref/sensorHub/inc_v1" -I"$ref/hwmon/include" \
        -std=gnu11 -Wall -Wextra -Werror -O2 "$src/stock449.c"
}
compile gcc -o "$out/abi/both"
compile aarch64-linux-gnu-gcc -static -o "$out/root/both"
"$out/abi/both" > "$out/mod/fixture.h"
cp "$out/mod/fixture.h" "$out/root/"
cp "$src"/{nano413.h,nano415.h,imu449.h,model449.c,fleur_tinysys.c} "$out/mod/"
cp "$src/../fleur-boot/ufs/ufs-a.h" "$out/mod/"
boot="$package/fleur-v23-a.img"
image="$package/Image"
owners="$package/../owners"
if grep -Fqx '7.4.0-fleur' "$kernel/include/config/kernel.release"; then
    # Тот же код с адаптацией GPIO, который использовала сборка 7.4.
    cmp "$package/tiny/imu449.h" "$src/imu449.h"
    cp "$package/tiny/fleur_tinysys.c" "$out/mod/"
    boot="$package/boot.img"
    image="$kernel/arch/arm64/boot/Image"
    owners="$package/owners"
fi
owners=$(realpath -e "${7:-$owners}")
cmp "$src/clk449.inc" "$owners/kernel/clk/clk449.inc"
mkdir -p "$out/mod"/{kernel/clk,scpsys,consys}
cp "$owners/kernel/clk"/{usb-health.h,infra-view.h,clk449.inc} "$out/mod/kernel/clk/"
cp "$owners/scpsys/port.h" "$out/mod/scpsys/"
cp "$owners/consys/preflight.h" "$out/mod/consys/"
cp "$owners/view.h" "$src/clock450.c" "$out/mod/"
echo 'obj-m := model449.o clock450.o' > "$out/mod/Makefile"
make -s -C "$kernel" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- M="$out/mod" LOCALVERSION= KCFLAGS=-Werror W=1 modules
cp "$out/mod"/{model449.ko,clock450.ko} "$out/root/"
cp "$busy" "$out/root/bin/busybox"
if [ -n "${6:-}" ]; then
    cp "$6" "$out/root/test-way449"
fi
python3 -B - "$src" "$boot" "$out/root" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path(sys.argv[1]).parent / 'fleur-boot/ufs'))
from build import boot, contents
fs = contents(boot.unpack(Path(sys.argv[2]).read_bytes())[1])
(Path(sys.argv[3]) / 'phone-init').write_bytes(fs['init'][1])
for name in ('miel-usb-clocks.ko','miel-pwrap.ko'):
    (Path(sys.argv[3]) / name).write_bytes(fs[name][1])
PY
if [ "$boot" = "$package/fleur-v23-a.img" ]; then
    cp "$package/init" "$out/root/phone-init"
    dtc -q -q -q -I dtb -O dts -o "$out/dt.dts" "$package/miel.dtb"
fi
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
b=/bin/busybox
fail() { echo TINY449_FAILED; $b poweroff -f; exit 1; }
$b mount -t devtmpfs devtmpfs /dev || fail
$b mount -t proc proc /proc || fail
$b mount -t sysfs sysfs /sys || fail
$b sh -n /phone-init || fail
/both > /arm.h && $b cmp /arm.h /fixture.h || fail
echo TINY449_ARM_ABI_OK
# Оба владельца должны линковаться. Без Miel поставщик PMIC отвергает probe.
$b insmod /miel-usb-clocks.ko || fail
if $b insmod /miel-pwrap.ko; then fail; fi
$b rmmod miel_usb_clocks || fail
echo TINY449_OWNERS_OK
$b insmod /clock450.ko || fail
d=/sys/bus/iio/devices/iio:device0
for n in $($b seq 1 20); do
    if $b insmod /model449.ko fault="$n"; then fail; fi
    test ! -e "$d" || fail
done
echo TINY449_NO_SCP_OK
# Отсутствие датчика, заглушка ALS, отказ WRITE, неверный CRC, нет данных.
for n in $($b seq 21 45); do
    $b insmod /model449.ko fault="$n" || fail
    test "$($b cat "$d/in_accel_x_raw")" = -125 || fail
    test "$($b cat "$d/in_anglvel_z_raw")" = 123 || fail
    case "$n" in
        21|23) test ! -e "$d/in_magn_x_raw" || fail
               test "$($b cat "$d/in_illuminance_raw")" = 321 || fail ;;
        22) test ! -e "$d/in_illuminance_raw" || fail
            test "$($b cat "$d/in_magn_y_raw")" = 2048 || fail ;;
        24|26) test ! -e "$d/in_magn_x_raw" && test ! -e "$d/in_illuminance_raw" || fail ;;
        37|45)
            for i in 1 2; do
                test "$($b cat "$d/in_illuminance_raw")" = 171 || fail
            done
            $b sleep 2
            if test "$n" = 37; then
                test "$($b cat "$d/in_illuminance_raw")" = 0 || fail
            elif $b cat "$d/in_illuminance_raw"; then fail; fi ;;
        27|36|44) expected=321
            if test "$n" != 27; then expected=789; fi
            for i in 1 2; do
                test "$($b cat "$d/in_illuminance_raw")" = "$expected" || fail
            done ;;
        28|29|30|31|32|33|34|35|38|39|40|41|42|43)
            if $b cat "$d/in_illuminance_raw"; then fail; fi
            test "$($b cat "$d/in_accel_x_raw")" = -125 || fail
            if test "$n" = 35 || test "$n" = 43; then $b sleep 2; fi
            if $b cat "$d/in_illuminance_raw"; then fail; fi ;;
        25) for file in in_magn_x_raw in_illuminance_raw; do
                test -f "$d/$file" || fail
                if $b cat "$d/$file"; then fail; fi
            done ;;
    esac
    $b rmmod model449 || fail
    test ! -e "$d" || fail
done
echo TINY449_OPTIONAL_OK
$b insmod /model449.ko || fail
for item in name:model-dual in_accel_x_raw:-125 in_accel_y_raw:250 in_accel_z_raw:9807 \
    in_anglvel_x_raw:-7505747 in_anglvel_y_raw:200012 in_anglvel_z_raw:123 \
    in_magn_x_raw:-3125 in_magn_y_raw:2048 in_magn_z_raw:-7 in_illuminance_raw:321 \
    in_magn_scale:0.000100000 in_accel_scale:0.001000000 in_anglvel_scale:0.000000133; do
    v=$($b cat "$d/${item%:*}") || fail
    echo "TINY449 check $item actual=$v"
    test "$v" = "${item#*:}" || fail
done
if test -x /test-way449; then
    /test-way449 || fail
else
    $b sleep 1
fi
if $b cat "$d/in_anglvel_z_raw";then fail;fi
if $b cat "$d/in_magn_x_raw"; then fail; fi
$b sleep 2
if $b cat "$d/in_illuminance_raw"; then fail; fi
$b rmmod model449 || fail
test ! -e "$d" || fail
echo TINY449_IIO_OK
$b poweroff -f
INIT
chmod 755 "$out/root/init"
(cd "$out/root" && find . -print0 | cpio --null -o -H newc --quiet | gzip -n > "$out/init.gz")
# Воспроизводим реальную четырёхбайтную строку от LK без доступа к MMIO.
timeout 15 "${QEMU:-qemu-system-aarch64}" -machine "virt,dumpdtb=$out/virt.dtb" \
    -cpu cortex-a76 -smp 2 -m 768 -nic none -nographic -monitor none
dtc -qqq -I dtb -O dts -o "$out/virt.dts" "$out/virt.dtb"
cat >> "$out/virt.dts" <<'DT'
/ {
    scp@10500000 {
        compatible = "mediatek,scp";
        reg = <0 0x10500000 0 0xc0000>;
        status = [6f 6b 61 79];
    };
};
DT
dtc -qqq -I dts -O dtb -o "$out/lk.dtb" "$out/virt.dts"
timeout 90 "${QEMU:-qemu-system-aarch64}" -machine virt -icount shift=3,align=off,sleep=off -cpu cortex-a76 -smp 2 -m 768 -nic none -nographic \
    -monitor none -no-reboot -dtb "$out/lk.dtb" -kernel "$image" -initrd "$out/init.gz" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1' > "$out/log" 2>&1
grep -E 'TINY449' "$out/log" | tail -12
! grep -Eq 'BUG:|WARNING:|Unknown symbol|disagrees about version|Internal error|Call trace:|Kernel panic|TINY449_FAILED' "$out/log" || exit 1
grep -q TINY449_SPLIT_OK "$out/log"
grep -q TINY449_LK_RESTORE_OK "$out/log"
grep -q TINY449_LK_V01_OK "$out/log"
grep -q TINY449_TX32_OK "$out/log"
grep -q TINY449_WRITE_OK "$out/log"
grep -q TINY449_OPTIONAL_SAMPLES_OK "$out/log"
grep -q TINY449_OPTIONAL_OK "$out/log"
grep -q TINY449_LATE_IPI_OK "$out/log"
for n in 21 22 23 24 26; do
    grep -Eq "TINY449_GET_DATA fault=$n requests=0[[:space:]]*$" "$out/log"
done
for n in 37 45; do
    grep -Eq "TINY449_GET_DATA fault=$n requests=2[[:space:]]*$" "$out/log"
done
for n in 25 27 28 29 30 31 32 33 34 35 36 38 39 40 41 42 43 44; do
    grep -Eq "TINY449_GET_DATA fault=$n requests=1[[:space:]]*$" "$out/log"
done
grep -q TINY449_IIO_OK "$out/log"
for pair in 1:-13 2:-34 3:-13 4:-34 5:-34 6:-13 7:-13 8:-13 9:-13 10:-71 11:-71 12:-110 13:-71 \
    14:-110 15:-74 16:-34 17:-61 18:-116 19:-61 20:-61; do
    grep -q "TINY449 fault=${pair%:*} err=${pair#*:}" "$out/log"
done
if [ -n "${6:-}" ]; then grep -q TINY449_WAYDROID_ABI_OK "$out/log"; fi
echo TINY449_TESTS_OK
