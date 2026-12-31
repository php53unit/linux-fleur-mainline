#!/bin/bash
# Оба прогона используют подмену fastboot. USB в гостя не передаётся.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$3")
bash "$lab/run352.sh" "$1" "$2" "$out" "${@:4}"
cd "$out"
mkdir fixture
cp "$lab"/{cases353,fastboot353.sh,slots369.sh} fixture/
install -m 700 "$lab/mock353" fixture/fastboot
(cd fixture && PATH="$PWD:/usr/bin:/bin" sh ./cases353)
cat >extra353.list <<EOF2
file /test353 $lab/test353 0700 0 0
file /run/fastboot $lab/mock353 0700 0 0
file /run/fastboot353.sh $lab/fastboot353.sh 0700 0 0
file /run/slots369.sh $lab/slots369.sh 0700 0 0
file /run/cases353 $lab/cases353 0700 0 0
EOF2
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra353.list | gzip -n >extra353.gz
cat ram344.gz extra353.gz >vm353.gz
timeout -k 3 90 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image344 -machine virt,gic-version=3 -dtb v343/vm/virt.dtb \
    -initrd vm353.gz -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test353' >vm353.log 2>&1
grep V370_CASES_OK vm353.log
grep V353_CASES_OK vm353.log
grep -q 'reboot: Power down' vm353.log
if grep -E 'V353_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' vm353.log; then exit 1; fi
echo QEMU_V353_OK
