#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-check}" in
check)
    logs=${2:-checks}
    for mode in slot duplicate live; do
        grep -qx V79_DONE "$logs/$mode.log"
        if [[ $mode != live ]]; then
            grep -qx V79_SLOT_DENY "$logs/$mode.log"
            grep -qx V79_REJECTED "$logs/$mode.log"
        fi
    done
    for n in {118..184} {187..191} {193..263}; do python3 -B "models/verify$n.py" "$logs"; done
    ;;
build)
    : "${KDIR:?}" "${REFS:?}"
    mkdir -p build
    for n in {118..143}; do
        input="$REFS/mtk.tar.gz"
        if [[ $n -ge 128 && $n -le 130 ]]; then input="$REFS/xiaomi"; fi
        python3 -B "models/profile$n.py" "$input" >"build/extract$n.h"
    done
    python3 -B models/profile151.py "$REFS/xiaomi" >build/extract151.h
    python3 -B models/profile160.py "$REFS/xiaomi" >build/extract160.h
    python3 -B models/profile166.py "$REFS/mtk.tar.gz" >build/extract166.h
    python3 -B models/profile171.py "$REFS/mtk.tar.gz" >build/extract171.h
    python3 -B models/profile179.py "$REFS/mtk.tar.gz" >build/extract179.h
    cp lab.c models/model*.h build/
    echo 'obj-m += lab.o' >build/Makefile
    make -s -C "$KDIR" M="$PWD/build" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" W=1 KCFLAGS=-Werror modules
    ;;
run)
    : "${KDIR:?}" "${BUSYBOX:?}"
    test -f build/lab.ko
    printf FLEUR227 >build/fw-ok
    printf FLEUR22 >build/fw-short
    printf FLEUR228 >build/fw-wrong
    python3 -B models/fixtures229.py
    cat >build/list <<EOF
dir /bin 0755 0 0
dir /dev 0755 0 0
dir /proc 0755 0 0
dir /sys 0755 0 0
dir /lib 0755 0 0
dir /lib/firmware 0755 0 0
dir /lib/firmware/fleur-lab229 0755 0 0
file /lib/firmware/fleur-lab229/shift $PWD/build/layout-shift 0444 0 0
file /lib/firmware/fleur-lab229/addr $PWD/build/layout-addr 0444 0 0
file /lib/firmware/fleur-lab229/flags $PWD/build/layout-flags 0444 0 0
file /lib/firmware/fleur-lab229/2 $PWD/build/layout-2 0444 0 0
file /lib/firmware/fleur-lab229/2a $PWD/build/layout-2a 0444 0 0
file /lib/firmware/fleur-lab229/bad $PWD/build/layout-bad 0444 0 0
dir /lib/firmware/fleur-lab227 0755 0 0
file /lib/firmware/fleur-lab227/ok $PWD/build/fw-ok 0444 0 0
file /lib/firmware/fleur-lab227/short $PWD/build/fw-short 0444 0 0
file /lib/firmware/fleur-lab227/wrong $PWD/build/fw-wrong 0444 0 0
nod /dev/console 0600 0 0 c 5 1
file /bin/busybox $BUSYBOX 0755 0 0
file /lab.ko $PWD/build/lab.ko 0400 0 0
file /init $PWD/guest-init 0755 0 0
EOF
    "$KDIR/usr/gen_init_cpio" build/list | gzip -n >build/guest.gz
    for mode in slot duplicate live; do
        case "$mode" in
            slot) args="androidboot.slot_suffix=_a reject" ;;
            duplicate) args="androidboot.slot_suffix=_b androidboot.slot_suffix=_b reject" ;;
            live) args="fleur_lab.spi255=1 androidboot.slot_suffix=_b" ;;
        esac
        opts=()
        if [[ -n ${QEMU_SHARE:-} ]]; then opts=(-L "$QEMU_SHARE"); fi
        timeout 120 qemu-system-aarch64 "${opts[@]}" -machine virt,gic-version=3 -accel tcg,thread=single \
            -icount shift=2,align=off,sleep=off -cpu cortex-a55 -smp 4 -m 2048M \
            -no-user-config -nodefaults -display none -serial stdio -monitor none -no-reboot -nic none \
            -kernel "$KDIR/arch/arm64/boot/Image" -initrd build/guest.gz \
            -append "console=ttyAMA0 rdinit=/init panic=-1 loglevel=7 printk.time=0 $args" \
            >"build/$mode.raw" 2>&1
        tr -d '\r' <"build/$mode.raw" >"build/$mode.log"
        if grep -Eq 'V79_FAIL|BUG:|WARNING:|Oops:|Kernel panic|Call trace:' "build/$mode.log"; then exit 1; fi
    done
    bash lab.sh check build
    ;;
*) exit 2 ;;
esac
