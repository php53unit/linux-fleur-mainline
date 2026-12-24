#!/usr/bin/env bash
# Собрать PWRAP с RTC поверх исходников рабочего образа B.
set -euo pipefail
src=$(realpath -e "${1:?Укажите каталог src поставщика PWRAP}")
kernel=$(realpath -e "${2:?Укажите каталог сборки ядра}")
out=${3:?Укажите новый каталог результата}
lab=$(cd "$(dirname "$0")" && pwd)
test ! -e "$out"
mkdir -p "$out/src"
out=$(realpath "$out")
cp -a "$src/." "$out/src/"
patch --batch --forward -d "$out/src" -p1 < "$lab/miel-rtc.diff"
cp "$lab/miel-rtc.h" "$out/src/pwrap/"
make -C "$kernel" M="$out/src/pwrap" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" W=1 modules
