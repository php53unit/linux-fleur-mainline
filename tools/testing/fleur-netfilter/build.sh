#!/usr/bin/env bash
# Собрать ядро ARM64 из текущего дерева в новом каталоге.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
lab="$root/tools/testing/fleur-netfilter"
base=$(realpath -e "${1:?Укажите исходный .config}")
out=${2:?Укажите новый каталог сборки}
test ! -e "$out"
mkdir -p "$out"
out=$(realpath "$out")
python3 - "$base" "$lab/config.fragment" "$out/.config" <<'PY'
from pathlib import Path
import re
import sys
base, fragment, output = map(Path, sys.argv[1:])
pattern = re.compile(r"^(?:# )?(CONFIG_[A-Za-z0-9_]+)(?:=| is not set)")
changes = {}
for line in fragment.read_text().splitlines():
    match = pattern.match(line)
    if match:
        changes[match[1]] = line
lines = [line for line in base.read_text().splitlines()
         if not ((match := pattern.match(line)) and match[1] in changes)]
output.write_text("\n".join(lines + list(changes.values())) + "\n")
PY
args=(-C "$root" O="$out" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" LOCALVERSION=)
make "${args[@]}" olddefconfig
python3 - "$lab/config.fragment" "$out/.config" <<'PY'
from pathlib import Path
import sys
requested, actual = (Path(p).read_text().splitlines() for p in sys.argv[1:])
missing = [line for line in requested if line.startswith("CONFIG_") and line not in actual]
if missing:
    raise SystemExit("Не применены параметры: " + ", ".join(missing))
PY
make "${args[@]}" -j"${JOBS:-$(nproc)}" Image.gz
