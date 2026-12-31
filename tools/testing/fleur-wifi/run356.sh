#!/bin/bash
# Только локальные образы. Телефон и физические диски не подключаются.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
base=$(realpath -e "$2")
lk=$(realpath -e "$4")
bash "$lab/run355.sh" "$1" "$base" "$out" "$lk"
cd "$out"
python3 -B "$lab/lk356.py" "$lk" "$base/boot-b-v351-wifi.img"
printf 'file /test356 %s/test356 0700 0 0\n' "$lab" >extra356.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra356.list | gzip -n >extra356.gz
cat ram344.gz extra356.gz >vm356.gz
b=androidboot.slot_suffix=_b
for mode in absent slot_b conflict repeated legacy; do
    case "$mode" in
        absent) args='' ;;
        slot_b) args="$b androidboot.slot=b" ;;
        conflict) args="$b androidboot.slot_suffix=_a" ;;
        repeated) args="$b $b" ;;
        legacy) args=androidboot.slot=b ;;
    esac
    timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
        -initrd vm356.gz -append "$(cat cmd356) console=ttyAMA0 panic=-1 rdinit=/test356 case356=$mode $args" >"$mode.log" 2>&1
    grep "V356_OK $mode " "$mode.log"
    grep -q 'reboot: Power down' "$mode.log"
    if grep -E 'V356_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:|FLEUR340' "$mode.log"; then exit 1; fi
done
echo QEMU_V356_OK
