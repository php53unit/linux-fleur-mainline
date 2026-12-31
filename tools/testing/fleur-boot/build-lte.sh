#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Подготовить новый комплект, сохраняя установленный каталог boot для отката.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
lab="$root/tools/testing/fleur-lte"
build=$(realpath -e "${1:?каталог сборки Fleur}")
out=${2:?новый каталог результата}
test ! -e "$out"
mkdir -p "$out"
out=$(realpath "$out")
export LOCALVERSION=
release=$(cat "$build/include/config/kernel.release")
case "$release" in
    6.18.71-fleur|7.4.0-fleur) ;;
    *) echo "Неизвестная сборка: $release" >&2; exit 1 ;;
esac
grep -q 'fleur_ccci_platform_register' "$build/Module.symvers"
python3 -B "$lab/build-md1-provider.py" --kernel-build "$build" --workdir "$out/provider"
python3 -B "$lab/check-native-module.py" --runtime --kernel-source "$root" \
    --kernel-build "$build" --workdir "$out/ccci"
target="$out/boot-$release"
mkdir "$target"
cp "$out/provider/fleur-md1-provider.ko" "$out/ccci/fleur-ccci.ko" "$lab/fleur-md1-start.py" "$target/"
for m in "$target"/*.ko; do
    test "$(modinfo -F vermagic "$m" | cut -d' ' -f1)" = "$release"
done
python3 - "$target" <<'PY'
import hashlib
import json
from pathlib import Path
import sys
target = Path(sys.argv[1])
hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(target.iterdir())}
(target / "modules.json").write_text(json.dumps(hashes, indent=2) + "\n")
PY
cp "$lab/fleur-cellular-start.py" "$out/"
