#!/bin/bash
# Один исходник наблюдателя, раздельные каталоги для образа и тестовых макетов.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
base=$1
dir=$2
model=$3
mkdir "$dir"
cp "$base/v343/native351/"{read.h,board.h,board340.inc,slot-b.h,miel-wmt-memory.h} "$dir/"
echo "ac954f7345a9d477d5f0b41a276096c6138f91a0efaa03983730d7ed2f578d2d  $dir/read.h" | sha256sum -c -
cp "$lab"/{lease342.h,context341.h,owner342.h,emi340.h,virt340.h,replay376.h} "$dir/"
cp "$lab/miel-preflight339.c" "$dir/miel-observe351.c"
printf 'obj-m := miel-observe351.o\nccflags-y += -DEMI340 -DEMI342 -DOBSERVE351 -DREPORT377\n' >"$dir/Makefile"
if [[ ${4:-377} == 378 ]]; then
    cp "$lab"/{control378.h,model378.h} "$dir/"
    echo 'ccflags-y += -DREPORT378' >>"$dir/Makefile"
fi
if [[ $model != native ]]; then
    [[ $model =~ ^[0-4]$ ]]
    echo "ccflags-y += -DVIRT340 -DREPLAY376=$model" >>"$dir/Makefile"
fi
make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror \
    KBUILD_EXTRA_SYMBOLS="$base/v343/emi/wmt.symvers" modules
aarch64-linux-gnu-objdump -dr "$dir/miel-observe351.ko" >"$dir/dis"
if [[ $model == native ]]; then
    grep -q __arm_smccc_smc "$dir/dis"
    if grep -Eq 'regulator_enable|clk_prepare_enable|ioremap|emi_mpu_set' "$dir/dis"; then exit 1; fi
elif grep -E '\s(smc|hvc)\s|smccc' "$dir/dis"; then exit 1; fi
