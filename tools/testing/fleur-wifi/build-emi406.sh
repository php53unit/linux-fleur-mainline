#!/bin/bash
# Собираем API EMI для существующего порта WMT/Gen4m в отдельном каталоге.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
port=$(realpath -e "$1")
out=$(realpath -e "$2")
[[ -d "$out" && -z $(ls -A "$out") ]]
mkdir "$out/emi" "$out/pwrap"
cp "$port"/emi/*.{c,h,inc} "$out/emi/"
cp "$port"/pwrap/*.h "$out/pwrap/"
cp "$lab"/transport406.{h,inc} "$out/emi/"
mode=${3:-native}
[[ $mode == native || $mode == virt || $mode == mmio ]]
if [[ $mode != native ]]; then cp "$lab"/{virt-emi406.inc,axi267.h,axi406.h} "$out/emi/"; fi
python3 - "$out/emi/miel-emi.c" "$mode" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()
old = "return miel_submit(&bounds, r, NULL);"
if text.count(old) != 1:
    sys.exit("Не найден единственный вызов miel_submit с NULL")
text = text.replace(old, "return submit406(&bounds, r);")
text = text.replace('static struct miel_bounds bounds;',
                    '#include "transport406.inc"\n\nstatic struct miel_bounds bounds;')
if sys.argv[2] != "native":
    text = text.replace("int mtk_emimpu_init_region(", '#include "virt-emi406.inc"\n\nint mtk_emimpu_init_region(', 1)
    text = text.replace("return submit406(&bounds, r);", "return virtual_submit406(r);")
    text = text.replace("transport=none", "transport=virt406")
    # Добавляем CONNAC только в госте. Устройство намеренно без MMIO/IRQ.
    text = text.replace('#include "virt-emi406.inc"', '#include "virt-emi406.inc"\n#include "axi267.h"')
    text = text.replace('if (!ret)\n\t\tpr_info("MIEL19 memory=', 'if (!ret)\n\t\tret = add267();\n\tif (!ret)\n\t\tpr_info("MIEL19 memory=')
    text = text.replace('static void __exit miel_emi_exit(void) {}',
                        'static void __exit miel_emi_exit(void) { platform_device_unregister(client267); }')
if sys.argv[2] != "native":
    if sys.argv[2] == "mmio":
        text = text.replace('#include "axi267.h"', '#include "axi406.h"')
    fixture = path.with_name("axi267.h")
    fixture.write_text(fixture.read_text().split("static int submit267(", 1)[0])
path.write_text(text, encoding="utf-8")
PY
cp "$port/emi/Makefile" "$out/emi/Makefile"
ln -s "$port/refs" "$out/refs"
make -s -C "$KDIR" M="$out/emi" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$port/emi/wmt.symvers" modules
aarch64-linux-gnu-nm "$out/emi/miel-emi.ko" >"$out/symbols"
grep -q '__ksymtab_miel_emi_run406$' "$out/symbols"
grep -q '__ksymtab_mtk_emimpu_set_protection$' "$out/symbols"
