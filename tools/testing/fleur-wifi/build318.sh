# Аппаратный объект остаётся вне stage. Проверяем наличие SMC только в нём.
cp "$lab"/{emi318.h,native318.h,native318.c,virt318.h} emi/
make -s -C "$KDIR" M="$out/emi" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror native318.o
aarch64-linux-gnu-objdump -d emi/native318.o >native318.dis
grep -Fq "__arm_smccc_smc" native318.dis
sed -i '/^static int exchange264(/i #include "virt318.h"
s/rx->apc \^= BIT(31);/return check318();/' emi/miel-emi.c
sed -i '/^MIEL19 V313 region=18 rc=-5/i MIEL19 V318 model=10 groups=4 reads=128 retry=blocked native=off' expected.txt
if [[ "$mode" == 319 ]]; then
    cp "$lab/owner319.h" emi/
    sed -i '/^static int check318/i #include "owner319.h"
    /pr_info("MIEL19 V318/i\	if (check319()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V319 changed=4 initial=4 missing=5 lock=2 replay=blocked' expected.txt
fi
