#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
bt="$lab/../fleur-bluetooth"
kdir=$(realpath -e "$1")
busy=$(realpath -e "$2")
out=$(realpath -m "$3")
mkdir "$out"
mkdir -p "$out/mod" "$out/root"/{bin,dev,proc,sys}
cp "$bt"/{mock-kernel411.c,bt411.inc,stp411.h} "$lab"/{gps412.inc,mock412.inc,diag413.inc} "$out/mod/"
cp "$lab/../fleur-lte/pwrap-base/pwrap/miel-pwrap.h" "$out/mod/"
printf '%s\n' 'obj-m := mock-kernel411.o' 'ccflags-y += -DMIEL412 -DGPS412_MODEL' > "$out/mod/Makefile"
make -s -C "$kdir" M="$out/mod" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION= \
    W=1 KCFLAGS=-Werror modules
cp "$out/mod/mock-kernel411.ko" "$out/root/"
cp "$busy" "$out/root/bin/busybox"
for f in "$lab/check412.c" "$lab/check-name413.c" "$bt/check-up411.c" "$bt/check-scan411.c"; do
    aarch64-linux-gnu-gcc -std=gnu11 -O2 -Wall -Werror -static "$f" -o "$out/root/$(basename "$f" .c)"
done
if [[ $# -eq 4 ]]; then
    cp "$kdir"/{lib/crypto/libarc4.ko,net/mac80211/mac80211.ko,drivers/net/wireless/virtual/mac80211_hwsim.ko} "$out/root/"
    # В штатном образе iw динамический. Забираем только его рабочий набор.
    python3 -B - "$lab/../fleur-boot/ufs" "$4" "$out/root" <<'IW'
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from build import boot, contents
files = contents(boot.unpack(Path(sys.argv[2]).read_bytes())[1])
for name in ('usr/sbin/iw', 'lib/ld-linux-aarch64.so.1', 'lib/aarch64-linux-gnu/libc.so.6',
             'lib/aarch64-linux-gnu/libnl-3.so.200', 'lib/aarch64-linux-gnu/libnl-genl-3.so.200',
             'lib/firmware/regulatory.db', 'lib/firmware/regulatory.db.p7s'):
    data = files[name][1]
    if not name.startswith('lib/firmware/') and (not data.startswith(b'\x7fELF') or data[18:20] != b'\xb7\x00'):
        raise ValueError(name)
    target = Path(sys.argv[3]) / ('iw' if name == 'usr/sbin/iw' else name)
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_bytes(data)
    target.chmod(0o644 if name.startswith('lib/firmware/') else 0o755)
IW
fi
cat >"$out/root/init" <<'INIT'
#!/bin/busybox sh
b=/bin/busybox
fail() { echo GPS412_FAILED; $b poweroff -f; exit 1; }
$b mount -t devtmpfs devtmpfs /dev || fail
$b mount -t proc proc /proc || fail
$b mount -t sysfs sysfs /sys || fail
wifi_check() {
    test -x /iw || return 0
    test -e /sys/class/net/wlan0/phy80211 || fail
    test "$($b cat /sys/class/net/wlan0/ifindex)" = "$idx" || fail
    test $(( $($b cat /sys/class/net/wlan0/flags) & 1 )) = 1 || fail
    /iw dev wlan0 info | $b grep -q 'type managed' || fail
}
if test -x /iw; then
    $b insmod /libarc4.ko || fail
    $b insmod /mac80211.ko || fail
    $b insmod /mac80211_hwsim.ko radios=1 || fail
    $b ip link set wlan0 up || fail
    idx=$($b cat /sys/class/net/wlan0/ifindex)
    wifi_check
    $b timeout 12 /iw dev wlan0 scan freq 2412 > /dev/null || fail
    echo GPS413_WIFI_BEFORE
fi
for f in 0 1 2 3 4 5 6 7; do
    $b insmod /mock-kernel411.ko gps_fault=$f || fail
    /check-up411 || fail
    if test "$f" = 0; then /check-name413 0 || fail; fi
    /check412 || fail
    case "$f" in
        4) expected="bytes=5 ack=1 type=2 op=6 size=1 status=3" ;;
        5) expected="bytes=5 ack=1 type=2 op=7 size=1 status=-1" ;;
        6) expected="bytes=4 ack=1 type=2 op=6 size=1 status=-1" ;;
        7) expected="bytes=5 ack=1 type=2 op=6 size=2 status=-1" ;;
        *) expected= ;;
    esac
    if test -n "$expected"; then
        $b grep -qx "on=1 $expected" /sys/module/mock_kernel411/parameters/gps416_l5 || fail
    fi
    if test "$f" = 2; then
        $b grep -q 'gps-event .*ack=1 err=-110' /sys/module/mock_kernel411/parameters/gps413_diag || fail
    fi
    /check-scan411 || fail
    test "$($b cat /sys/module/mock_kernel411/parameters/bt411_state)" = registered || fail
    wifi_check
    $b rmmod mock_kernel411 || fail
    wifi_check
done
$b insmod /mock-kernel411.ko mock_adie420=0x6631 || fail
/check-up411 && /check412 && /check-scan411 || fail
$b grep -qx 'adie=6631 opens=1 tx=9 rx=9 read=9 unsupported=12' /sys/module/mock_kernel411/parameters/gps420_l1 || fail
$b grep -qx 'hw=8a00 fw=8a01 calls=80403980 refused=80401000 overflow=0' /sys/module/mock_kernel411/parameters/gps421_l1 || fail
echo GPS421_ABI_OK
$b grep -qx 'opened=0 busy=2' /sys/module/mock_kernel411/parameters/gps422_l1 || fail
echo GPS422_EXCLUSIVE_OK
wifi_check
$b rmmod mock_kernel411 || fail
for op in name eir class; do
for f in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do
    $b insmod /mock-kernel411.ko || fail
    /check-up411 || fail
    /check-name413 "$f" "$op" || fail
    if test "$f" = 4 || test "$f" = 7 || test "$f" = 8 || test "$f" = 10; then /check412 && /check-scan411 || fail; fi
    wifi_check
    $b rmmod mock_kernel411 || fail
    wifi_check
done
done
if test -x /iw; then
    $b timeout 12 /iw dev wlan0 scan freq 2412 > /dev/null || fail
    echo GPS413_WIFI_AFTER
fi
echo GPS413_BTIF_OK
echo GPS412_MODEL_OK
$b poweroff -f
INIT
chmod 755 "$out/root/init"
(cd "$out/root"; find . -print0 | cpio --null -o -H newc --quiet | gzip -n >"$out/init.gz")
timeout 165 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a76 -smp 2 -m 768 \
    -nic none -nographic -monitor none -no-reboot -kernel "$kdir/arch/arm64/boot/Image" \
    -initrd "$out/init.gz" -append 'console=ttyAMA0 rdinit=/init panic=-1' > "$out/log" 2>&1
grep -E 'GPS41[235]_|MIEL411|Assertion|fail' "$out/log" | tail -20
! grep -Eq 'BUG:|WARNING:|Internal error|refcount_t:|Call trace:|Kernel panic' "$out/log" || exit 1
if [[ $# -eq 4 ]]; then
    grep -q 'GPS413_WIFI_BEFORE' "$out/log"
    grep -q 'GPS413_WIFI_AFTER' "$out/log"
fi
grep -q 'GPS420_MT6631_L1_ONLY' "$out/log"
grep -q 'GPS416_L1_RETAINED' "$out/log"
grep -q 'GPS413_BTIF_OK' "$out/log"
grep -q 'GPS412_MODEL_OK' "$out/log"

