#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
k=$(realpath -e "$1")
bb=$(realpath -e "$2")
out=$(realpath -m "$3")
q=${QEMU:-qemu-system-aarch64}
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
mkdir "$out"
cd "$out"
mkdir -p phone vm root/{bin,proc,sys,dev,board}
for target in vm phone;do
    cp "$lab/test-wlan25.c" "$target/"
    echo 'obj-m := test-wlan25.o' >"$target/Makefile"
    if [[ $target == vm ]];then
        cp "$lab"/{test-irq25.h,test-pm25.c} vm/
        echo 'obj-m += test-pm25.o' >>vm/Makefile
        echo 'CFLAGS_test-wlan25.o += -DPM25_VIRT' >>vm/Makefile
    fi
    make -s -C "$k" M="$out/$target" W=1 KCFLAGS=-Werror modules
done
cp phone/test-wlan25.ko root/board/
cp vm/*.ko root/
install -m755 "$bb" root/bin/busybox
install -m755 "$lab/init-wlan25.sh" root/init
(cd root;find . -print0|cpio --null --quiet -o -H newc |gzip -n >../init.gz)
timeout 100 "$q" -machine virt -cpu cortex-a76 -smp 8 -m 1024 \
    -nic none -nographic -monitor none -no-reboot \
    -kernel "$k/arch/arm64/boot/Image" -initrd init.gz \
    -append 'console=ttyAMA0 rdinit=/init panic=-1 suspend.pm_test_delay=1' >wlan.log 2>&1 ||
    { tail -28 wlan.log;exit 1; }
grep 'WLAN25_' wlan.log
if grep -Eq 'WARNING: CPU|BUG:|Kernel panic|Call trace:|Oops:|WLAN25_FAIL|Unknown symbol' wlan.log;then
    exit 1
fi
grep -q 'WLAN25_OK' wlan.log
grep -q 'WLAN25_ENTER_REJECT_OK' wlan.log
test "$(grep -c '^RING .*PM25 platform enter' wlan.log)" = 1
grep -q '^RING .*PM25 platform return -95' wlan.log
test "$(grep -c 'PM25 wake paused wlan0 CCIF_AP_DATA' wlan.log)" = 4
test "$(grep -c 'PM25 wake restored wlan0 CCIF_AP_DATA' wlan.log)" = 4
if grep -Eq 'PM25 wake .*fail|PM25 wake not restored' wlan.log;then exit 1;fi
sha256sum phone/test-wlan25.ko
