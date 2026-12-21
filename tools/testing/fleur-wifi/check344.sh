#!/bin/bash
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
cd "$1"
opts=(-L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg -smp 2 -m 8448M -nodefaults
      -display none -monitor none -serial stdio -nic none -kernel Image344
      -machine virt,gic-version=3 -dtb v343/vm/virt.dtb)
args='console=ttyAMA0 panic=-1 mem=8192M'
# Дополнительный init существует только в виртуальной машине.
printf 'file /test344 %s/test344 0700 0 0\n' "$lab" >extra.list
if [[ ${2:-344} == 351 || ${2:-344} == 375 ]]; then
    cat >>extra.list <<EOF
file /test351 $lab/test351 0700 0 0
file /guest351.ko $PWD/v343/guest351/miel-observe351.ko 0600 0 0
file /once351 $PWD/once351 0700 0 0
EOF
elif [[ ${2:-344} == 348 ]]; then
    cat >>extra.list <<EOF
file /test348 $lab/test348 0700 0 0
file /model348.ko $PWD/gps348/model348.ko 0600 0 0
file /guest348.ko $PWD/v343/guest348/miel-preflight343.ko 0600 0 0
file /once348 $PWD/once348 0700 0 0
EOF
elif [[ ${2:-344} == 347 ]]; then
    printf "file /test347 %s/test347 0700 0 0\n" "$lab" >>extra.list
elif [[ ${2:-344} == 346 ]]; then
    printf "file /test346 %s/test346 0700 0 0\n" "$lab" >>extra.list
fi
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra.list | gzip -n >extra.gz
cat ram344.gz extra.gz >vm344.gz
slot=androidboot.slot_suffix=_b
for mode in B DUPLICATE; do
    flags=$slot
    if [[ $mode == DUPLICATE ]]; then flags="$slot $slot duplicate344"; fi
    timeout -k 3 60 qemu-system-aarch64 "${opts[@]}" -initrd vm344.gz \
        -append "$args rdinit=/test344 $flags" >"$mode.log" 2>&1
    grep "V344_${mode}_OK" "$mode.log"
    grep -q 'reboot: Power down' "$mode.log"
done
# Без дисков штатный init остаётся в резервном режиме RAM.
rc=0
timeout -k 3 25 qemu-system-aarch64 "${opts[@]}" -initrd ram344.gz \
    -append "$args rdinit=/init" >fallback.log 2>&1 || rc=$?
test "$rc" = 124
grep 'MIEL-SD RAM_FALLBACK' fallback.log
grep -q "MIEL-USB INIT" fallback.log
if grep -E 'MIEL344|MIEL-WMT' fallback.log; then exit 1; fi
if grep -E 'V344_ABORT|Unknown symbol|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:|invalid module format|wlan_drv_gen4m' B.log DUPLICATE.log fallback.log; then exit 1; fi
if [[ ${2:-344} == 351 || ${2:-344} == 375 ]]; then
    grep V351_REPORT_OK B.log
    grep 'V340 cases=12' B.log
    python3 -B "$lab/test345.py" "$2"
    echo QEMU_V351_OK
elif [[ ${2:-344} == 348 ]]; then
    grep V348_PROVIDER_OK B.log
    python3 -B "$lab/test345.py" 348
    echo QEMU_V348_OK
elif [[ ${2:-344} == 347 ]]; then
    grep V347_FIELDS_OK B.log
    python3 -B "$lab/test345.py" 347
    echo QEMU_V347_OK
elif [[ ${2:-344} == 346 ]]; then
    grep V346_FIELDS_OK B.log
    python3 -B "$lab/test345.py" 346
    echo QEMU_V346_OK
elif [[ ${2:-344} == 345 ]]; then
    python3 -B "$lab/test345.py"
    echo QEMU_V345_OK
else
    echo QEMU_V344_OK
fi
