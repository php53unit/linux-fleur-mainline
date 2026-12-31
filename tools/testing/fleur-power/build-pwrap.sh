#!/bin/bash
# Сборка кнопки поверх исходников работающего miel_pwrap.
set -euo pipefail
src=$(realpath -e "${1:?Укажите каталог src исходников miel_pwrap}")
kdir=$(realpath -e "${2:?Укажите каталог сборки ядра}")
out=${3:?Укажите новый каталог результата}
lab=$(cd "$(dirname "$0")" && pwd)
test ! -e "$out"
mkdir -p "$out/src"
out=$(realpath "$out")
cp -a "$src/." "$out/src/"
git -C "$out/src" apply --check "$lab/miel-power-poll.patch"
git -C "$out/src" apply "$lab/miel-power-poll.patch"
make -C "$kdir" M="$out/src/pwrap" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- modules
