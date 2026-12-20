#!/bin/bash
# Сравниваем один и тот же модуль на двух описаниях клиента в QEMU.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
out=$(realpath -e "$2")
test -z "$(ls -A "$out")"
: "${KDIR:?}" "${QEMU_SHARE:?}"
v18="$archive/slot-b-v18-wifi"
cd "$out"
for n in 18 65; do
    files="$v18/files"
    if [[ "$n" == 65 ]]; then files="$archive/slot-b-v65-wifi-boot/files"; fi
    gzip -dc "$files/miel-v$n-wifi.cpio.gz" | cpio --quiet -i --to-stdout miel-wmt-memory.ko >"memory$n.ko"
done
cmp memory18.ko memory65.ko
echo '98681399b2e1e6d117a34e24c52e1c8dc3b5c60dc26a766e5277932405946ee8  memory65.ko' | sha256sum -c -
cp "$v18/src/"{vm-memory.py,prepare.py,verify.py,memory-v9.txt} "$v18/files/checked-merged.dtb" .
version=${3:-271}
case "$version" in
    303) source "$lab/guest303.sh" ;;
    304) source "$lab/guest304.sh" ;;
    305) source "$lab/guest305.sh" ;;
    306) source "$lab/guest306.sh" ;;
    271) cp memory65.ko guest.ko ;;
    272) source "$lab/guest272.sh" ;;
    274|276|277|279|280|281|282|283|284|285|286|287|288|289|290|291|292|293|294|295|296|297|298|299|300|301|302)
        if [[ $version == 302 ]]; then source "$lab/guest302.sh"; fi
        if [[ $version == 295 || $version == 296 || $version == 297 || $version == 298 || $version == 299 ]]; then source "$lab/guest295.sh"; fi
        if [[ $version == 286 || $version == 287 ]]; then cp "$lab/probe281.c" .; fi
        if [[ $version == 282 || $version == 283 || $version == 284 || $version == 285 || $version == 288 || $version == 289 || $version == 290 || $version == 291 || $version == 292 || $version == 293 || $version == 294 ]]; then
            cp "$archive/slot-b-v53-wifi/src/scpsys/restore47.h" "$lab/probe281.c" .
            echo "b4558fd19527d01b224aa938aaccc68c211832cbeb22cbd49ce317c6dd0092d0  restore47.h" | sha256sum -c -
            sed -i 's/"vcn18"/"fleur-virt281"/g' restore47.h
        fi
        if [[ $version == 280 ]]; then source "$lab/guest280.sh"; fi
        cp "$lab"/{preflight270.h,csr274.h} .
        if [[ $version == 283 || $version == 284 || $version == 285 || $version == 288 || $version == 289 || $version == 290 || $version == 291 || $version == 292 || $version == 293 || $version == 294 ]]; then
            cp "$lab/probe282.c" probe283.c
            source "$lab/guest283.sh"
            if [[ $version == 284 || $version == 285 || $version == 288 || $version == 289 || $version == 290 || $version == 291 || $version == 292 || $version == 293 || $version == 294 ]]; then source "$lab/guest284.sh"; fi
            if [[ $version == 285 || $version == 288 || $version == 289 || $version == 290 || $version == 291 || $version == 292 || $version == 293 || $version == 294 ]]; then source "$lab/guest285.sh"; fi
            if [[ $version == 288 || $version == 289 || $version == 290 || $version == 291 || $version == 292 || $version == 293 || $version == 294 ]]; then python3 "$lab/guest288.py"; fi
            if [[ $version == 289 ]]; then python3 "$lab/guest289.py"; fi
            if [[ $version == 290 ]]; then python3 "$lab/guest290.py"; fi
            if [[ $version == 291 || $version == 292 || $version == 293 || $version == 294 ]]; then python3 "$lab/guest291.py"; fi
            if [[ $version == 292 || $version == 293 || $version == 294 ]]; then python3 "$lab/guest292.py"; fi
            if [[ $version == 293 || $version == 294 ]]; then python3 "$lab/guest293.py"; fi
            if [[ $version == 294 ]]; then
                cp "$archive/slot-b-v53-wifi/src/sspm/channel51.h" .
                echo 'f55079ba02d3015c6d35dc9319952255c8d7c1eed99896a55403ef7fb7131bec  channel51.h' | sha256sum -c -
                python3 "$lab/guest294.py"
            fi
        elif [[ $version == 298 || $version == 299 ]]; then
            cp "$archive/slot-b-v53-wifi/src/sspm/ipi50.h" .
            echo "8d7278da9866a902d0a41b104dd55f5fdee510ef779929262683239ec2dfe617  ipi50.h" | sha256sum -c -
            python3 "$lab/guest298.py"
            if [[ $version == 299 ]]; then python3 "$lab/guest299.py"; fi
        elif [[ $version == 301 ]]; then
            python3 "$lab/guest301.py"
        elif [[ $version == 296 ]]; then
            python3 "$lab/guest296.py"
        else
            cp "$lab/probe$version.c" .
        fi
        if [[ $version == 279 ]]; then
            cp "$v18/src/pwrap/"{miel-wmt,miel-pwrap}.h .
            echo "0fa0365578162fad073114c1abcfb54363a56bdab33c15d736328b4144a1b67f  miel-wmt.h" | sha256sum -c -
        fi
        echo "obj-m := probe$version.o" >Makefile
        make -s -C "$KDIR" M="$out" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
        cp "probe$version.ko" guest.ko ;;
    *) exit 2 ;;
esac
if [[ $version != 303 && $version != 304 && $version != 305 && $version != 306 ]]; then aarch64-linux-gnu-gcc -Wall -Wextra -Werror -static -O2 "$lab/init271.c" -o init; fi
cat >list <<LIST
dir /sys 0755 0 0
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
file /init init 0700 0 0
file /memory.ko guest.ko 0600 0 0
LIST
if [[ $version == 303 || $version == 304 || $version == 305 || $version == 306 ]]; then sed -i "/memory.ko/d" list; fi
"$KDIR/usr/gen_init_cpio" list | gzip -n >guest.gz
opts=(-L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg -smp 2 -m 8448M -nodefaults -display none
      -monitor none -serial stdio -nic none -kernel "$v18/files/Image" -initrd guest.gz
      -append 'console=ttyAMA0 rdinit=/init panic=-1 mem=8192M printk.time=0')
qemu-system-aarch64 "${opts[@]}" -machine virt,gic-version=3,dumpdtb=virt.dtb
python3 vm-memory.py virt.dtb
modes=(disabled okay)
if [[ $version == 302 ]]; then route302; modes+=(badpin offline); fi
if [[ $version == 294 ]]; then modes+=(receipt uncertain unfenced changed); fi
if [[ $version == 292 || $version == 293 ]]; then modes+=(missed applied); fi
if [[ $version == 272 ]]; then modes+=(reg consys wrongpool); fi
if [[ $version == 279 ]]; then modes+=(wrongpool); fi
if [[ $version == 274 ]]; then modes+=(reg short shifted); fi
if [[ $version == 276 || $version == 277 ]]; then
    test "$(fdtget -tx "$archive/slot-b-v65-wifi-boot/files/checked-merged.dtb" /wifi@18000000 interrupts)" = "0 11d 4"
    if [[ $version == 277 ]]; then modes+=(board duplicate inactive); else modes+=(board control edge); fi
fi
for mode in "${modes[@]}"; do
    cp virt.dtb "$mode.dtb"
    wifi=/wifi@18000000
    status=okay
    fault_prop=test,off-timeout
    if [[ $version == 293 ]]; then fault_prop=test,on-timeout; fi
    case "$mode" in
        disabled) status=disabled ;;
        badpin) fdtput -tx "$mode.dtb" /miel-wifi-resources mboxes "$(fdtget -tx virt.dtb /sspm@10400000 phandle)" 1 ;;
        offline) fdtput -ts "$mode.dtb" /sspm@10400000 status disabled ;;
        receipt|uncertain|unfenced|changed)
            case "$mode" in receipt) n=1 ;; uncertain) n=2 ;; unfenced) n=3 ;; changed) n=4 ;; esac
            fdtput -t x "$mode.dtb" /chosen test,receipt "$n" ;;
        missed) fdtput -t x "$mode.dtb" /chosen "$fault_prop" 1 ;;
        applied) fdtput -t x "$mode.dtb" /chosen "$fault_prop" 2 ;;
        board|duplicate|inactive) fdtput -t x "$mode.dtb" "$wifi" interrupts 0 11d 4 ;;
        control) fdtput -t x "$mode.dtb" "$wifi" interrupts 0 70 4 ;;
        edge) fdtput -t x "$mode.dtb" "$wifi" interrupts 0 11d 1 ;;
        reg) fdtput -t x "$mode.dtb" "$wifi" reg 0 18000000 0 100000 ;;
        short) fdtput -t x "$mode.dtb" "$wifi" reg 0 18000000 0 1000 ;;
        shifted) fdtput -t x "$mode.dtb" "$wifi" reg 0 18100000 0 100000 ;;
        consys) fdtput -t s "$mode.dtb" /consys@18002000 status okay ;;
        wrongpool)
            ref=$(fdtget -t x virt.dtb /consys@18002000 memory-region)
            fdtput -t x "$mode.dtb" "$wifi" memory-region "$ref" ;;
    esac
    if [[ $version == 277 ]]; then
        fdtput -t x "$mode.dtb" "$wifi" reg 0 18000000 0 100000
        if [[ $mode == duplicate || $mode == inactive ]]; then
            fdtput -c "$mode.dtb" /other-wifi
            fdtput -t s "$mode.dtb" /other-wifi compatible mediatek,wifi
            fdtput -t x "$mode.dtb" /other-wifi interrupts 0 70 4
            if [[ $mode == inactive ]]; then fdtput -t s "$mode.dtb" /other-wifi status disabled; fi
        fi
    fi
    fdtput -t s "$mode.dtb" "$wifi" status "$status"
    timeout 80 qemu-system-aarch64 "${opts[@]}" -machine virt,gic-version=3 -dtb "$mode.dtb" |
        tr -d '\r' >"$mode.log"
    if grep -Eq 'BUG:|WARNING: CPU|Kernel panic|Oops:|Call trace:' "$mode.log"; then exit 1; fi
    grep -q 'reboot: Power down' "$mode.log"
    if [[ $version == 303 || $version == 304 || $version == 305 || $version == 306 ]]; then
        sed -n "s/^PROBE$version /V$version $mode /p" "$mode.log" >>result
        continue
    fi
    if [[ $version != 271 && $version != 272 ]]; then
        grep -Exq "V271 errno=19 regions=0(reboot: Power down)?" "$mode.log"
        sed -n "s/^.*PROBE$version /V$version $mode /p" "$mode.log" >>result
        continue
    fi
    grep '^V271 ' "$mode.log" | sed "s/^V271 /V$version $mode /" >>result
done
cp okay.dtb restored.dtb
fdtput -t s restored.dtb /wifi@18000000 status disabled
dtc -q -I dtb -O dts -o restored.dts restored.dtb
dtc -q -I dtb -O dts -o disabled.dts disabled.dtb
cmp restored.dts disabled.dts
cat result
cmp result "$lab/checks/wmt$version.log"
