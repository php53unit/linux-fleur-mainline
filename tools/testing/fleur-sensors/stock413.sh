#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
ref=$(realpath -e "$1")
out=$(realpath -m "$2")
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out/linux"
cd "$ref"
sha256sum --check --strict <<'SHA'
712972550a3d72fd8c4af83b4fc13f036b773f5f5691f2f7f3c20a8914c24c10  accelerometer/accelhub/accelhub.c
4182132f9bf484b58f50b38b5487759902b66e3337b8c3a020a0f95ed764add6  sensorHub/SCP_nanoHub/SCP_nanoHub.c
8f5f5a75387658c74776c1b4ec65a3d8cd7fc41126be8da75612d83b34f1ba93  sensorHub/inc_v1/SCP_sensorHub.h
fb16db6506611f1e2613367aa68db006b57fc1674d31fb84ac9c42c5d88fd8d5  hwmon/include/hwmsensor.h
SHA
grep -q 'data.vender_div = 1000;' accelerometer/accelhub/accelhub.c
grep -q '^#define SENSOR_IPI_SIZE 48$' sensorHub/SCP_nanoHub/SCP_nanoHub.c
# Атомики есть в SensorState, который не участвует в разметке кадров.
printf 'typedef int atomic_t;\ntypedef long long atomic64_t;\n' >"$out/linux/atomic.h"
compile_stock() {
    "$@" -I"$out" -IsensorHub/inc_v1 -Ihwmon/include -std=gnu11 -Wall -Wextra -Werror -O2 "$here/stock413.c"
}
compile_stock gcc -o "$out/stock"
compile_stock aarch64-linux-gnu-gcc -static -o "$out/stock-arm"
"$out/stock" >"$out/fixture.h"
echo NANO413_ABI_OK
