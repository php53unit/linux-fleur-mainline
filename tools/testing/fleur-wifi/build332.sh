v77="$archive/slot-b-v77-wifi"
v53="$archive/slot-b-v53-wifi/src"
(cd "$v77" && sha256sum --quiet -c - <<'SUMS'
625960f64c6c0f070092c0f50f2034e6c1871e76eece0040f0f3b44aaaa9c0e3  sspm/transport58.c
271a54fc47b25b3f7f30b5877449e387e2bfaac1163a23319a484282cbb45374  sspm/vcn77.h
89a08c7fe1f5e84463fc77e8f08f2248ee3e0bb66e2d243e79f78fd05e0be75d  vm-sspm/vm77.c
SUMS
)
cp "$lab"/{rail332.h,virt332.h} emi/
cp "$v53/view.h" .
mkdir -p refs/sspm
cp "$v53"/refs/sspm/*.h refs/sspm/
# Берём только транспорт PMIC и определения полей, без trial58 и цикла vm77.
sed '/^static int state58/,/^}/d; /^\/\* Вызов только/,$d' "$v77/sspm/transport58.c" >emi/transport332.inc
sed -n '/^static_assert(IPIS_C_PMIC_OUT_OFFSET/,/^struct cycle77 {/ { /^struct cycle77 {/!p; }' "$v77/sspm/vcn77.h" >emi/fields332.inc
{
    echo 'static u32 wrap_read(u32); static void wrap_write(u32, u32);'
    sed '/^static int pmic_read/,$d' pwrap/operations.h | sed 's|"miel-pwrap.h"|"../pwrap/miel-pwrap.h"|'
    echo '#include "../pwrap/wacs-view.h"'
    sed -n '19,94p' "$v77/vm-sspm/vm77.c"
    echo '}'
} >emi/wacs332.inc
echo '#include "rail332.h"' >>emi/native318.c
# Проверка совместимости с аппаратным поставщиком WACS2 вне гостя.
mkdir -p link332/{pwrap,consys,scpsys}
cp view.h link332/
cp "$v53"/pwrap/{*.h,Makefile,miel-pwrap.c} link332/pwrap/
cp "$v53"/consys/*.h link332/consys/
cp "$v53"/scpsys/*.h link332/scpsys/
make -s -C "$KDIR" M="$out/link332/pwrap" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror miel-pwrap.o
