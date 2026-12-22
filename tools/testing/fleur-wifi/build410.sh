#!/bin/bash
# Используем результаты сборки v409 той же архитектуры и режима.
set -euo pipefail
kind=$1
[[ $kind == guest || $kind == native ]]
lab=$(cd "$(dirname "$0")" && pwd)
gen="$V409/gen-$kind/check/vendor/mediatek/kernel_modules/connectivity"
old="$V409/mod-$kind"
root=$(realpath -e "$2")
cd "$root"
mkdir -p conn wmt emi
cp "$old"/{wlan_drv_gen4m.ko,wmt_drv.ko} .
cp "$old"/wmt/miel-wmt-memory.ko wmt/
cp "$old"/emi/miel-emi.ko emi/
cp "$RAM405"/native/*.h conn/
cp "$lab"/{conn405.c,gen4m-live406.h,rom-live406.h,axi-snapshot406.h,mock405.h,lease342.h,owner406.h,session407.h,owner407.inc,irq278.h,wmt408.h,stp410.inc,btif410.inc,mock410.inc} conn/
python3 -B "$lab/patch-conn406.py" conn/conn405.c
python3 -B "$lab/patch-conn407.py" conn/conn405.c
sed -i '/^\s*r->pre_rst = 1;$/a\	if (preflight408)\n		goto out;' conn/conn405.c
[[ $(grep -c 'if (preflight408)' conn/conn405.c) == 1 ]]
printf '%s\n' 'obj-m := conn405.o' 'ccflags-y += -DMIEL408 -DMIEL410' >conn/Makefile
extra="$BOOT/kernel/clk/Module.symvers $RAM405/pwrap/src/pwrap/Module.symvers"
if [[ $kind == guest ]]; then
    extra=""
    echo 'ccflags-y += -DVIRT405' >>conn/Makefile
fi
symbols="$old/wmt/Module.symvers $old/emi/Module.symvers $gen/wlan/core/gen4m/Module.symvers $gen/common/Module.symvers $extra"
make -s -C "$KDIR" M="$root/conn" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$symbols" modules
aarch64-linux-gnu-nm -u conn/conn405.ko >imports
for f in crc16 miel_emi_check407 miel_gen4m_live406 miel_wmt_memory_block406; do
    grep -q " U $f$" imports
done
echo "V410_MODULES_OK $kind"
