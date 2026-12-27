#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Берём транспорт HIDL из waydroid-sensors, заменяем только SensorFW.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
ref=$(realpath -e "$1")
out=$(realpath -m "$2")
cd "$ref"
sha256sum -c - <<'HASH'
40217f7a22a320597d76ddccc66eae0b821ef724dc8f386a924de14992ccd9de  service.cpp
a7dc83fa32b955ce2457699d89698913867c42b07c1e4555851cae0070cb6fd0  hybrisbindertypes.h
HASH
mkdir "$out"
cp hybrisbindertypes.h "$out"
cp "$src/way449.h" "$out/Sensors.h"
cp "$src/way449.cpp" "$out/"
# Ответ с пустым списком динамических датчиков не имеет элемента 0.
sed -e 's/\&event_vec\[0\]/event_vec.data()/g' -e 's/\&sensors_vec\[0\]/sensors_vec.data()/g' service.cpp > "$out/service.cpp"
cd "$out"
if [ -z "${CFLAGS449:-}" ]; then
    CFLAGS449=$(pkg-config --cflags libgbinder libglibutil glib-2.0)
    LIBS449=$(pkg-config --libs libgbinder libglibutil glib-2.0)
fi
read -ra flags <<< "$CFLAGS449"
read -ra libs <<< "$LIBS449"
cxx=("${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra "${flags[@]}")
"${cxx[@]}" -Werror -c way449.cpp
"${cxx[@]}" -Wno-unused-parameter service.cpp way449.o "${libs[@]}" -o fleur-sensord
"${cxx[@]}" -Werror -DFLEUR_IMU_TEST -static way449.cpp -o test-way449
if grep -aFq model-dual fleur-sensord; then exit 1; fi
file fleur-sensord test-way449
