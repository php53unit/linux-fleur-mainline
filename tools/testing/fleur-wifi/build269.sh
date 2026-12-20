#!/bin/bash
# Сборка только копии Gen4m v19, без изменения исходного комплекта.
set -euo pipefail
umask 077
work=$(realpath -e "$1")
dest=$(realpath -e "$2")
: "${KDIR:?}"
test -z "$(ls -A "$dest")"
tree=check/vendor/mediatek/kernel_modules/connectivity
gen=$tree/wlan/core/gen4m
file=$gen/os/linux/hif/axi/axi.c
cd "$work"
sha256sum --quiet -c - <<SUMS
dc0f033850cad76e76de5c2657aead43cec064fa4c48abc730ccb189a24cac37  $file
d4d61a6dbc8c1a951411280c756bb80bbc9451f9b68bc38643d6b65d370ab23d  check/modules.sh
SUMS
mkdir -p "$dest/$tree/wlan/core"
cp -r "$gen" "$dest/$tree/wlan/core/"
find "$tree/common" "$tree/wlan/adaptor" -type f -name "*.h" -exec cp --parents -t "$dest" {} +
cp -r fw pwrap emi "$dest/"
cp --parents check/modules.sh {diag,check/btif,check/bridge}/Module.symvers "$tree"/{common,wlan/adaptor}/Module.symvers "$dest/"
mkdir "$dest/refs"
cp -r refs/xiaomi "$dest/refs/"
cd "$dest"
# Не используем объекты и команды предыдущей сборки.
find "$gen" -type f \( -name '*.o' -o -name '*.ko' -o -name '*.cmd' -o -name '*.mod' -o -name '*.mod.c' -o -name Module.symvers -o -name modules.order \) -delete
python3 - "$file" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = "\tif (!axiCsrIoremap(pdev))\n\t\tgoto exit;\n\n"
anchor = "\tg_prPlatDev = pdev;"
if s.count(old) != 1 or s.count(anchor) != 1:
    raise SystemExit("mtk_axi_probe")
s = s.replace(old, "").replace(anchor, """	/* Не публикуем устройство без доступного окна регистров. */
	if (!axiCsrIoremap(pdev)) {
		pr_info("V269 AXI missing CSR ret=%d\\n", -ENODEV);
		return -ENODEV;
	}

""" + anchor)
p.write_text(s)
p = Path("check/modules.sh")
s = p.read_text().replace("make -s -k", "make -s").replace("for dir in common wlan/adaptor wlan/core/gen4m;do", """
tree="$base/vendor/mediatek/kernel_modules/connectivity"
symbols="$symbols $tree/common/Module.symvers $tree/wlan/adaptor/Module.symvers"
for dir in wlan/core/gen4m;do""")
p.write_text(s)
PY
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=local
export KBUILD_BUILD_TIMESTAMP="Wed Dec 16 00:00:00 UTC 2026" KBUILD_BUILD_VERSION=1
(cd check && bash modules.sh "$(realpath -e "$KDIR/source")" "$KDIR")
cp "$gen/wlan_drv_gen4m.ko" .
test -s wlan_drv_gen4m.ko
