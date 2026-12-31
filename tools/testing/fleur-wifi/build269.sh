#!/bin/bash
# Сборка только копии Gen4m v19, без изменения исходного комплекта.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
mode=${3:-269}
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
python3 - "$file" "$mode" "$lab" <<'PY'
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
if sys.argv[2] in ("270", "275", "278"):
    from hashlib import sha256
    p = p.parents[2] / "gl_init.c"
    if sha256(p.read_bytes()).hexdigest() != "15dffb3c38bf48b2c7699fecf100dd0c178a0b7ae7065fa40971065a26ecebf6":
        raise SystemExit("gl_init.c")
    s = p.read_text()
    needle = "\t\tret = miel_wmt_require_emi();"
    if s.count(needle) != 1:
        raise SystemExit("EMI")
    lab = Path(sys.argv[3])
    guard = (lab / "preflight270.h").read_text()
    if sys.argv[2] == "278":
        guard = (lab / "csr274.h").read_text() + (lab / "irq278.h").read_text() + guard
        guard = guard.replace("ret = 0;", r'pr_info("MIEL19 V278 ready=%d before_emi=1\n", miel_csr274(pdev) && miel_irq278(pdev));')
        if guard.count("V278 ready") != 1 or "ret = 0;" in guard:
            raise SystemExit("guard278")
    if sys.argv[2] == "275":
        guard = (lab / "csr274.h").read_text() + guard
        guard = guard.replace("ret = 0;", r'''pr_info("MIEL19 V275 exact=%d before_emi=1\n", miel_csr274(pdev));''')
        # Даже при совпадении диапазона стенд обязан остановиться до EMI.
        if "ret = 0;" in guard or guard.count("V275 exact") != 1:
            raise SystemExit("guard275")
    s = s.replace("static int initWlan(void)\n{", guard + "\nstatic int initWlan(void)\n{")
    if s.count("static int miel_preflight270(void)") != 1:
        raise SystemExit("initWlan")
    p.write_text(s.replace(needle, "\t\tret = miel_preflight270();\n\t\tif (ret)\n\t\t\treturn ret;\n" + needle))
p = Path("check/modules.sh")
s = p.read_text().replace("make -s -k", "make -s").replace("for dir in common wlan/adaptor wlan/core/gen4m;do", """
tree="$base/vendor/mediatek/kernel_modules/connectivity"
symbols="$symbols $tree/common/Module.symvers $tree/wlan/adaptor/Module.symvers"
for dir in wlan/core/gen4m;do""")
p.write_text(s)
PY
if [[ "$mode" == 406 || "$mode" =~ ^40[789]-(native|guest)$ ]]; then
    cp "$lab"/{gen4m-live406.h,axi-snapshot406.h,stop-dma406.h} "$(dirname "$file")/"
    python3 -B "$lab/patch-gen4m406.py" "$file"
    if [[ "$mode" != 406 ]]; then
        python3 -B "$lab/patch-gen4m407.py" "$file" "407-${mode#*-}"
    fi
fi
if [[ "$mode" =~ ^40[89]-(native|guest)$ ]]; then
    # WMT и Gen4m должны видеть один и тот же действующий сеанс EMI.
    cp -r "$work/$tree/common/." "$tree/common/"
    find "$tree/common" -type f \( -name '*.o' -o -name '*.ko' -o -name '*.cmd' -o -name '*.mod' -o -name '*.mod.c' -o -name Module.symvers -o -name modules.order \) -delete
    cp "$lab/wmt408.h" emi/
    cp "${EMI408:?}/Module.symvers" emi/
    python3 -B "$lab/patch-wmt408.py" "$tree"
    if [[ $mode == 409-* ]]; then
        cp "$lab"/{probe409.h,probe409.inc,ack409.h,start-ack409.inc,ring409.h,poll409.inc} emi/
        python3 -B "$lab/patch-gen4m409.py" "$gen" "$mode"
    fi
    sed -i 's|$tree/common/Module.symvers $tree/wlan/adaptor/Module.symvers|$tree/wlan/adaptor/Module.symvers|;s/^for dir in wlan\/core\/gen4m;do/for dir in common wlan\/core\/gen4m;do/' check/modules.sh
fi
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=local
export KBUILD_BUILD_TIMESTAMP="Wed Dec 16 00:00:00 UTC 2026" KBUILD_BUILD_VERSION=1
(cd check && bash modules.sh "$(realpath -e "$KDIR/source")" "$KDIR")
cp "$gen/wlan_drv_gen4m.ko" .
if [[ "$mode" =~ ^40[89]-(native|guest)$ ]]; then cp "$tree/common/wmt_drv.ko" .; fi
test -s wlan_drv_gen4m.ko
