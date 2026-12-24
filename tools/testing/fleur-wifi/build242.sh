#!/bin/bash
# Работать только с отдельной копией исходников клиента v53.
set -euo pipefail
: "${KDIR:?}" "${TMPDIR:?}"
src=$(realpath "${1:?}")
root=$(mktemp -d "$TMPDIR/fleur242.XXXXXXXX")
mkdir "$root/kernel"
cp -R "$src"/{consys,pwrap,refs,scpsys,spm,sspm,wmt,view.h} "$root/"
cp -R "$src/kernel/clk" "$root/kernel/"
cp "$(dirname "$0")/models/model242.h" "$root/sspm/"
cd "$root"
python3 - <<'PY'
from pathlib import Path
p = Path("sspm/ipi50.h")
s = p.read_text(encoding="utf-8")
a = s.index("		valid = a.args_count == 1")
b = s.index("		of_node_put(a.np);", a)
if s[a:b].strip() != """valid = a.args_count == 1 && a.args[0] == 2 &&
			of_device_is_available(a.np) &&
			of_device_is_compatible(a.np, "xiaomi,miel-v23-sspm") &&
			!strcmp(of_node_full_name(a.np), "/sspm@10400000");""":
    raise SystemExit("V242_SOURCE")
s = s[:a] + '''		valid = miel_route242(&a, "/sspm@10400000") &&
			of_device_is_compatible(a.np, "xiaomi,miel-v23-sspm");
''' + s[b:]
p.write_text(s.replace("#include <linux/ktime.h>", '#include <linux/ktime.h>\n#include "model242.h"'), encoding="utf-8")
PY
compile242() {
    make -s -C "$KDIR" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- M="$root/$1" \
        W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="${2:-}" modules
}
for dir in consys kernel/clk pwrap wmt; do compile242 "$dir"; done
compile242 spm "$root/consys/Module.symvers $root/kernel/clk/Module.symvers $root/pwrap/Module.symvers"
compile242 scpsys "$root/spm/Module.symvers $root/pwrap/Module.symvers $root/wmt/Module.symvers"
echo "$root/scpsys/miel-wifi-resources.ko"
