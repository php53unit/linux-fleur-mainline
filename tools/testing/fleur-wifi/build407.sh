#!/bin/bash
# BASE — комплект v351, RAM405 — проверенная сборка v405, PORT — порт v19.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
kind=$2
[[ "$kind" == guest || "$kind" == native ]]
gen=$(realpath -e "$3")
version=${4:-407}
[[ $version == 407 || $version == 408 || $version == 409 ]]
[[ -z $(ls -A "$out") ]]
cd "$out"
mkdir wmt emi pwrap conn
cp "$BASE"/v343/wmt342/{miel-wmt-memory.c,miel-wmt-memory.h,Makefile} wmt/
cp "$BASE"/v343/pwrap/*.h pwrap/
cp "$lab"/{provider406.h,lease342.h,owner406.h} wmt/
sed -i 's/provider342.h/provider406.h/' wmt/miel-wmt-memory.c
build() {
    make -s -C "$KDIR" M="$out/$1" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
        W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$2" modules
}
build wmt ""
ln -s "$PORT/refs" refs
cp "$PORT"/emi/{miel-emi.c,*.h,Makefile} emi/
cp "$lab"/{lease342.h,owner406.h,session407.h,transport406.h,transport406.inc,emi407.inc} emi/
if [[ $version -ge 408 ]]; then
    cp "$lab"/{smc408.inc,virt408.inc} emi/
    echo 'ccflags-y += -DMIEL408' >>emi/Makefile
    sed -i 's/without EMI writes/with verified EMI SET/;s/Транспорт для записи в EMI отсутствует./Транспорт в сеансе владельца./' emi/miel-emi.c
fi
python3 -B - <<'PY'
from pathlib import Path
p = Path("emi/miel-emi.c")
s = p.read_text(encoding="utf-8")
a = '#include "slot-b.h"\n#include "miel-wmt-memory.h"\n#include "miel-stage.h"'
b = 'static struct miel_bounds bounds;'
c = 'return miel_submit(&bounds, r, NULL);'
if any(s.count(k) != 1 for k in (a,b,c)):
    raise SystemExit("miel-emi")
p.write_text(s.replace(a, '').replace(b, a+'\n#include "emi407.inc"')
             .replace(c, 'return submit407(r);').replace('transport=none','transport=session407'),
             encoding='utf-8')
PY
cp "$RAM405"/native/*.h conn/
cp "$lab"/{conn405.c,gen4m-live406.h,rom-live406.h,axi-snapshot406.h,mock405.h,lease342.h,owner406.h,session407.h,owner407.inc,irq278.h} conn/
python3 -B "$lab/patch-conn406.py" conn/conn405.c
python3 -B "$lab/patch-conn407.py" conn/conn405.c
# Совместный запуск с pinctrl экрана требует экспортированного интерфейса ядра.
if [[ ${FLEUR_PINCTRL:-0} == 1 ]]; then
    python3 -B "$lab/patch-pinctrl410.py" conn/conn405.c
fi
echo 'obj-m := conn405.o' >conn/Makefile
if [[ $version -ge 408 ]]; then
    cp "$lab/wmt408.h" conn/
    echo 'ccflags-y += -DMIEL408' >>conn/Makefile
    sed -i '/^\s*r->pre_rst = 1;$/a\	if (preflight408)\n		goto out;' conn/conn405.c
    [[ $(grep -c 'if (preflight408)' conn/conn405.c) == 1 ]]
fi
extra="$BOOT/kernel/clk/Module.symvers $RAM405/pwrap/src/pwrap/Module.symvers"
if [[ "$kind" == guest ]]; then
    echo 'ccflags-y += -DVIRT407' >>emi/Makefile
    echo 'ccflags-y += -DVIRT405' >>conn/Makefile
    extra=""
fi
build emi "$out/wmt/Module.symvers"
if [[ $version -ge 408 ]]; then
    EMI408="$out/emi" bash "$lab/build269.sh" "$PORT" "$gen" "$version-$kind"
    cp "$gen/wmt_drv.ko" .
    extra+=" $gen/check/vendor/mediatek/kernel_modules/connectivity/common/Module.symvers"
fi
sym="$gen/check/vendor/mediatek/kernel_modules/connectivity/wlan/core/gen4m/Module.symvers"
build conn "$out/wmt/Module.symvers $out/emi/Module.symvers $sym $extra"
cp "$gen/wlan_drv_gen4m.ko" .
aarch64-linux-gnu-nm -u conn/conn405.ko >imports
for f in miel_wmt_memory_block406 miel_wmt_memory_session miel_gen4m_live406 miel_gen4m_init407 miel_emi_boot407; do
    grep -q " U $f$" imports
done
echo "V${version}_MODULES_OK $kind"
