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
aarch64-linux-gnu-gcc -Wall -Wextra -Werror -static -O2 "$lab/init271.c" -o init
cat >list <<LIST
dir /sys 0755 0 0
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
file /init init 0700 0 0
file /memory.ko memory65.ko 0600 0 0
LIST
"$KDIR/usr/gen_init_cpio" list | gzip -n >guest.gz
opts=(-L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg -smp 2 -m 8448M -nodefaults -display none
      -monitor none -serial stdio -nic none -kernel "$v18/files/Image" -initrd guest.gz
      -append 'console=ttyAMA0 rdinit=/init panic=-1 mem=8192M printk.time=0')
qemu-system-aarch64 "${opts[@]}" -machine virt,gic-version=3,dumpdtb=virt.dtb
python3 vm-memory.py virt.dtb
for mode in disabled okay; do
    cp virt.dtb "$mode.dtb"
    fdtput -t s "$mode.dtb" /wifi@18000000 status "$mode"
    timeout 80 qemu-system-aarch64 "${opts[@]}" -machine virt,gic-version=3 -dtb "$mode.dtb" |
        tr -d '\r' >"$mode.log"
    if grep -Eq 'BUG:|WARNING: CPU|Kernel panic|Oops:|Call trace:' "$mode.log"; then exit 1; fi
    grep -q 'reboot: Power down' "$mode.log"
    grep '^V271 ' "$mode.log" | sed "s/^V271 /V271 $mode /" >>result
done
cp okay.dtb restored.dtb
fdtput -t s restored.dtb /wifi@18000000 status disabled
dtc -q -I dtb -O dts -o restored.dts restored.dtb
dtc -q -I dtb -O dts -o disabled.dts disabled.dtb
cmp restored.dts disabled.dts
cat result
cmp result "$lab/checks/wmt271.log"
