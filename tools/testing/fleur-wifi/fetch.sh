#!/bin/bash
set -euo pipefail
: "${REFS:?}"
mkdir -p "$REFS"
cd "$REFS"
mtk=a548129c64029e3eb12a6d73270a0dd43a459569
xiaomi=32022887f842ec64e317fc22745fedf35e982837

# Не заменяем уже скачанные исходники. Профили дополнительно проверяют файлы.
fetch() {
    if [[ ! -f "$2" ]]; then
        mkdir -p "$(dirname "$2")"
        curl -fLsS --retry 2 "$1" -o "$2.part"
        mv "$2.part" "$2"
    fi
}
fetch "https://codeload.github.com/MiCode/MTK_kernel_modules/tar.gz/$mtk" mtk.tar.gz
for path in drivers/clk/mediatek/clk-mt6781-pg.c \
            drivers/clk/mediatek/clk-mt6781.c \
            include/dt-bindings/clock/mt6781-clk.h \
            drivers/misc/mediatek/debug_latch/lastbus/{Makefile,lastbus.c,mt6781/plat_lastbus.c} \
            drivers/misc/mediatek/devapc/devapc-mt6781.{c,h} \
            drivers/misc/mediatek/emi/mt6785/{Makefile,mpu_platform.c,mpu_platform.h} \
            drivers/misc/mediatek/emi/submodule/{elm_v2,mpu_v1}.c \
            drivers/memory/mediatek/{Makefile,emicen.c,emiisu.c,emimpu.c} \
            drivers/base/dma-coherent.c lib/bitmap.c \
            drivers/misc/mediatek/systracker/{systracker_interface_v2.c,systracker_v2.h,mt6785/systracker_platform.c}; do
    fetch "https://raw.githubusercontent.com/MiCode/Xiaomi_Kernel_OpenSource/$xiaomi/$path" "xiaomi/$path"
done
