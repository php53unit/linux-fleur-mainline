#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Только сборка на ПК. Образ Android не создаётся.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
lab="$root/tools/testing"
archive=$(realpath -e "${1:?архив external-6.18.71.tar.gz}")
out=$(realpath -e "${2:?каталог с готовой сборкой в build}")
k="$out/build"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
test "$(realpath -e "$k/source")" = "$root"
test "$(cat "$k/include/config/kernel.release")" = 7.4.0-fleur
test -s "$k/Module.symvers"
for option in RUST ANDROID_BINDER_IPC_RUST FLEUR_CCCI; do
    grep -qx "CONFIG_$option=y" "$k/.config"
done
for path in external make-ext ufs owners wake tiny tiny-src lte; do
    if [[ -e $out/$path || -L $out/$path ]]; then
        echo "Каталог или файл уже существует — $out/$path" >&2
        exit 1
    fi
done
bash "$here/prepare-external.sh" "$archive" "$out"
python3 -B "$here/ufs/adapt-root-modules.py" "$out/external"
patch -d "$out/external" -p1 --fuzz=0 --batch --forward < "$here/external-7.4.diff"
patch -d "$out/external" -p1 --fuzz=0 --batch --forward < "$here/gen4m-7.4.diff"
# Сохраняем состав общего владельца связи из проверенного образа №18.
cp "$lab"/fleur-gps/{gps412.inc,diag413.inc} "$out/external/conn/"
echo 'ccflags-y += -DMIEL412' >> "$out/external/conn/Makefile"
bash "$out/make-ext" -j"${JOBS:-4}" modules

mkdir "$out/ufs"
cp "$here/ufs/"{Kbuild,miel-ufs-clocks.c,miel-ufs-start.c,ufs-a.h} "$out/ufs/"
make -s -C "$k" M="$out/ufs" modules
bash "$lab/fleur-sensors/owners449.sh" "$k" "$out/external" "$out/owners"
bash "$lab/fleur-power/build-wake24.sh" "$k" "$out/owners" "$out/wake"
# Снимок второго Codex остаётся пригодным для старого ядра.
sensors="$lab/fleur-phone/redmi11/fleur-tinysys/tools/testing/fleur-sensors"
mkdir -p "$out/tiny-src"/{fleur-sensors,fleur-boot/ufs}
cp "$here/ufs/ufs-a.h" "$out/tiny-src/fleur-boot/ufs/"
cp "$sensors"/{build449.sh,imu449.h,nano413.h,nano415.h} "$out/tiny-src/fleur-sensors/"
sed -e 's@<linux/of_gpio.h>@<linux/miel-gpio.h>@' -e 's/of_get_named_gpio(/miel_gpio_number(/' \
    "$sensors/fleur_tinysys.c" >"$out/tiny-src/fleur-sensors/fleur_tinysys.c"
grep -Fq 'miel_gpio_number(np, "vsram_chk_gpio", 0)' "$out/tiny-src/fleur-sensors/fleur_tinysys.c"
bash "$out/tiny-src/fleur-sensors/build449.sh" "$k" "$out/owners" "$out/tiny"
bash "$here/build-lte.sh" "$k" "$out/lte"

# Версии владельцев из owners и wake заменяют базовые копии.
mapfile -d '' files < <(find "$out/external" -type f -name '*.ko' -print0)
test "${#files[@]}" -eq 25
files+=("$out/ufs/"*.ko "$out/owners/kernel/clk/miel-usb-clocks.ko"
       "$out/wake/pwrap/miel-pwrap.ko" "$out/tiny/fleur_tinysys.ko"
       "$out/lte/boot-7.4.0-fleur/"*.ko)
test "${#files[@]}" -eq 32
for file in "${files[@]}"; do
    test "$(modinfo -F vermagic "$file" | cut -d' ' -f1)" = 7.4.0-fleur
done
echo "FLEUR_74_MODULES_OK ${#files[@]}"
