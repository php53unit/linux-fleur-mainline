#!/bin/bash
# Только virt. К образу на диске тестовые файлы не добавляются.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
dir=$(realpath -e "$1")
dt=$(realpath -e "$2")
pmic=$(realpath -e "$3")
mode=$4
version=${5:-407}
[[ $version == 407 || $version == 408 ]]
cd "$dir"
case "$mode" in
    ok|emi27|lock|replay|timeout|duplicate|native|quarantine) ;;
    emi18|gps|control|torn|denied|wrong|changed|active) [[ $version == 408 ]] ;;
    *) exit 2 ;;
esac
flags=androidboot.slot_suffix=_b
if [[ $mode == duplicate ]]; then flags="$flags $flags"; fi
printf '%s\n' "$mode" >"mode-$mode"
cat >"$mode.list" <<LIST
file /guest407 $lab/guest407 0700 0 0
file /mode407 $dir/mode-$mode 0400 0 0
file /vm-pmic.ko $pmic 0600 0 0
LIST
if [[ $mode == native ]]; then
    extra=$(mktemp -d "$dir/refuse.XXXXXXXX")
    cp "$RAM405"/native/*.h "$lab/refuse407.c" "$extra/"
    echo 'obj-m := refuse407.o' >"$extra/Makefile"
    make -s -C "$KDIR" M="$extra" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
    echo "file /refuse407.ko $extra/refuse407.ko 0600 0 0" >>"$mode.list"
fi
"$KDIR/usr/gen_init_cpio" -t 1797379200 "$mode.list" | gzip -n >"$mode-extra.gz"
cat "ram$version.gz" "$mode-extra.gz" >"$mode-vm.gz"
timeout -k 3 85 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none -no-reboot \
    -kernel Image -machine virt,gic-version=3 -dtb "$dt" -initrd "$mode-vm.gz" \
    -append "console=ttyAMA0 panic=-1 mem=8192M rdinit=/guest407 $flags" >"$mode.log" 2>&1
grep -q 'reboot: Power down' "$mode.log"
if grep -E 'V407_UNEXPECTED_POWER|Unknown symbol|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' "$mode.log"; then exit 1; fi
grep -E 'MIEL407 (owner=|test=)|V407_RESERVES' "$mode.log"
case "$mode" in
    ok)
        grep 'MIEL407 MODEL Gen4m netregister=0' "$mode.log"
        grep 'MIEL407 owner=wlan0:0:1' "$mode.log"
        grep V407_NETDEV "$mode.log"
        grep 'type managed' "$mode.log"
        grep -q V407_RESERVES_BLOCKED "$mode.log" ;;
    quarantine)
        grep -q 'MIEL407 owner=quarantine:-117:1' "$mode.log"
        grep -q V407_RESERVES_BLOCKED "$mode.log"
        grep -q 'scan=skipped' "$mode.log" ;;
    *)
        if grep -Eq 'V407_NETDEV|MIEL407 MODEL Gen4m' "$mode.log"; then exit 1; fi
        case "$mode" in
            emi27) grep -q 'owner=emi27:-13:0' "$mode.log" ;;
            lock) grep -q 'owner=emi18:-61:0' "$mode.log" ;;
            replay) grep -q 'owner=axi:' "$mode.log" ;;
            timeout) grep -q 'load=mcu-timeout' "$mode.log" ;;
            duplicate) grep -q 'test=duplicate rc=1' "$mode.log" ;;
            native) grep -q 'owner=session:-19:0' "$mode.log" ;;
        esac ;;
esac
if [[ $version == 408 && $mode != duplicate ]]; then
    grep -q '^MIEL408 slot=B ' "$mode.log"
    case "$mode" in
        ok|quarantine) smc=5:4:reject4; grep -q 'MIEL408 WMT wifi_on=0' "$mode.log" ;;
        timeout) smc=5:4:reject4 ;;
        emi27|emi18) smc=0:0:initial ;;
        gps|control) smc=0:0:$mode ;;
        torn) smc=2:1:mismatch ;;
        denied) smc=3:2:set ;;
        lock|wrong) smc=5:4:unproven ;;
        changed|replay) smc=5:4:mismatch ;;
        native|active) smc=0:0:idle ;;
    esac
    grep -q " smc408=$smc sha256=" "$mode.log"
    if [[ $smc != 0:* ]]; then grep -q V407_RESERVES_BLOCKED "$mode.log"; fi
fi
echo "V${version}_QEMU_OK $mode"
