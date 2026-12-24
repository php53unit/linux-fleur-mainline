#!/bin/bash
set -euo pipefail
# Сохраняем совместимость с модулями исходного Debian.
export LOCALVERSION=
if [ "$#" -ne 4 ]; then
    echo "Использование: $0 <config> <base-boot.img> <пустой-каталог-сборки> <output.img>" >&2
    exit 2
fi
root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
config=$(realpath "$1")
base=$(realpath "$2")
mkdir -p "$3"
build=$(realpath "$3")
output=$(realpath -m "$4")
if [ -n "$(ls -A "$build")" ]; then
    echo "Каталог сборки должен быть пустым" >&2
    exit 2
fi
cp "$config" "$build/.config"
"$root/scripts/config" --file "$build/.config" -e WWAN -e FLEUR_CCCI
make -C "$root" O="$build" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" olddefconfig
grep -qx 'CONFIG_FLEUR_CCCI=y' "$build/.config"
make -C "$root" O="$build" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" -j"${JOBS:-8}" Image
make -C "$root" O="$build" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" modules_prepare scripts_dtc
KDIR="$build" KBUILD_EXTRA_SYMBOLS="$build/vmlinux.symvers"     bash "$root/tools/testing/fleur-lte/build411-pwrap.sh"     "$root/tools/testing/fleur-lte/pwrap-base" "$build/pwrap411"
python3 "$root/tools/testing/fleur-lte/pack-staged-md1.py" "$base"     "$build/arch/arm64/boot/Image" "$build/scripts/dtc" "$output"     --pwrap "$build/pwrap411/src/pwrap/miel-pwrap.ko"
