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
[[ $version == 407 || $version == 408 || $version == 409 || $version == 410 ]]
cd "$dir"
case "$mode" in
    ok|emi27|lock|replay|timeout|duplicate|native|quarantine) ;;
    emi18|gps|control|torn|denied|wrong|changed|active) [[ $version -ge 408 ]] ;;
    irq|own|fwmap|startseq|startstatus|startlen|starteid|startpoll|txpending) [[ $version -ge 409 ]] ;;
    btif|query|mode|full|chip|cal|ackonly|calzero|callog|restore|logonly|logshort|callong|calcrc|calop|calstatus|calsub) [[ $version == 410 ]] ;;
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
    ok|calzero|callog|callong)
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
if [[ $version -ge 408 && $mode != duplicate ]]; then
    grep -q "^MIEL$version slot=B " "$mode.log"
    case "$mode" in
        ok|calzero|callog|callong|quarantine) smc=5:4:reject4; grep -q 'MIEL408 WMT wifi_on=0' "$mode.log" ;;
        timeout|irq|own|fwmap|startseq|startstatus|startlen|starteid|startpoll|txpending|btif|query|mode|full|chip|cal|ackonly|restore|logonly|logshort|calcrc|calop|calstatus|calsub) smc=5:4:reject4 ;;
        emi27|emi18) smc=0:0:initial ;;
        gps|control) smc=0:0:$mode ;;
        torn) smc=2:1:mismatch ;;
        denied) smc=3:2:set ;;
        lock|wrong) smc=5:4:unproven ;;
        changed|replay) smc=5:4:mismatch ;;
        native|active) smc=0:0:idle ;;
    esac
    grep -q " smc408=$smc " "$mode.log"
    if [[ $smc != 0:* ]]; then grep -q V407_RESERVES_BLOCKED "$mode.log"; fi
fi
if [[ $version -ge 409 && $mode != duplicate ]]; then
    case "$mode" in
        ok|calzero|callog|callong) probe=ready:0:00000000 ;;
        quarantine) probe=parent:-61:00000000 ;;
        irq) probe=irq:-16:0000013d ;;
        own) probe=own:-110:000003c2 ;;
        fwmap) probe=fwmap:-2:00000101 ;;
        startseq) probe=startseq:-116:07010600 ;;
        startstatus) probe=startstatus:-121:07010701 ;;
        startlen) probe=startlen:-90:0000001c ;;
        starteid) probe=starteid:-71:07040700 ;;
        startpoll) probe=startpoll:-110:060308c0 ;;
        txpending) probe=txpending:-110:000b000a ;;
        *) probe=idle:0:00000000 ;;
    esac
    stp=""
    if [[ $version == 410 ]]; then
        case "$mode" in
            btif) state=btif:-16:00 ;;
            query) state=query:-110:00 ;;
            mode) state=mode:-71:01 ;;
            full) state=full:-74:03 ;;
            chip) state=chip:-116:07 ;;
            cal) state=cal:-121:ff ;;
            logonly|logshort) state=cal:-110:ff ;;
            calcrc) state=cal:-74:ff ;;
            calop|calsub) state=cal:-71:ff ;;
            calstatus) state=cal:-121:ff ;;
            restore) state=cal:-71:ff ;;
            ackonly) state=full:-110:03 ;;
            *) if [[ $probe == idle:* ]]; then state=idle:0:00; else state=ready:0:1ff; fi ;;
        esac
        case "$mode" in
            calzero) cal=w021402000000 ;;
            logonly) cal=d80506c3c646961676e6f73746963206672616d65$(printf "%0188d" 0) ;;
            logshort) cal=d80506c3c646961676e6f73746963206672616d65 ;;
            callong) cal=x02142a020001 ;;
            calcrc) cal=hb6422e26 ;;
            calop) cal=x02132a020001 ;;
            calstatus) cal=x02142a020101 ;;
            calsub) cal=x02142a020003 ;;
            restore) cal=w021402000002 ;;
            cal) cal=w021402000101 ;;
            *) if [[ $state == ready:* ]]; then cal=w021402000001; else cal=none; fi ;;
        esac
        stp=" stp410=$state cal410=$cal"
    fi
    grep -q " probe409=$probe$stp sha256=" "$mode.log"
fi
echo "V${version}_QEMU_OK $mode"
