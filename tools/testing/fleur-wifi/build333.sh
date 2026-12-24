clock=link332/scpsys/clocks.h
echo "62402a552f1e7bfcb44c9fbeededd7f136ea4b2b534f1cdd1c63fa5570762cde  $clock" | sha256sum -c -
# Не регистрируем второго поставщика CCF для общих регистров.
sed '/^static int sp_prepare/,$d;s|"../consys/|"../link332/consys/|' "$clock" >emi/scpsys333.inc
echo '#endif' >>emi/scpsys333.inc
cp "$lab"/{clock333.h,virt333.h} emi/
echo '#include "clock333.h"' >>emi/native318.c
