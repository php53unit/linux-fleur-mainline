#!/usr/bin/env bash
set -euo pipefail
export LOCALVERSION=
boot=$(realpath -e "${1:?исходный каталог pwrap}")
dest=${2:?пустой каталог сборки}
kdir=$(realpath -e "${KDIR:?укажите KDIR}")
lab=$(cd "$(dirname "$0")" && pwd)
wifi=$(realpath "$lab/../fleur-wifi")
mkdir -p "$dest"
dest=$(realpath "$dest")
[[ -z $(ls -A "$dest") ]] || { echo 'Каталог должен быть пустым' >&2; exit 1; }
mkdir "$dest/src"
(cd "$boot" && find . -type f ! -name '*.mod.c' \( -name '*.h' -o -name '*.c' \) -exec cp --parents {} "$dest/src" \;)
cp "$boot/view.h" "$dest/src/"
cp "$wifi"/{pulse393.h,pulse393-api.h,rails401.h,rails401-api.h} "$lab/md1-rail411.h" "${lab%/tools/testing/fleur-lte}/include/linux/miel-pwrap-md1.h" "$dest/src/pwrap/"
mv "$dest/src/pwrap/miel-pwrap-md1.h" "$dest/src/pwrap/md1-rail411-api.h"
python3 - "$dest/src/pwrap/miel-pwrap.c" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text()
anchor = '#include "native32.h"'
if anchor not in s:
    raise SystemExit("Не найдено место подключения")
for header in ("pulse393.h", "rails401.h", "md1-rail411.h"):
    inc = f'#include "{header}"'
    if inc not in s:
        s = s.replace(anchor, anchor + "\n" + inc)
        anchor = inc
p.write_text(s)
PY
echo 'obj-m := miel-pwrap.o' > "$dest/src/pwrap/Makefile"
make -s -C "$kdir" M="$dest/src/pwrap" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
