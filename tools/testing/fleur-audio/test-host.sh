#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
${CC:-cc} -std=c11 -Wall -Wextra -Werror "$lab/test-rate.c" -o "$out/test-rate"
"$out/test-rate"
${CC:-cc} -std=c11 -Wall -Wextra -Werror "$lab/test-lineout.c" -o "$out/test-lineout"
"$out/test-lineout"
${CC:-cc} -std=c11 -Wall -Wextra -Werror "$lab/test-amp.c" -o "$out/test-amp"
"$out/test-amp"
${CC:-cc} -std=c11 -Wall -Wextra -Werror "$lab/test-policy.c" -o "$out/test-policy"
"$out/test-policy"
${CC:-cc} -std=c11 -Wall -Wextra -Werror "$lab/test-rail.c" -o "$out/test-rail"
"$out/test-rail"
python3 -B "$lab/test-dtb.py" --dtc "${DTC:-dtc}"
python3 -B "$lab/test-build-dtb.py" --dtc "${DTC:-dtc}" --fdtoverlay "${FDTOVERLAY:-fdtoverlay}"
python3 -B "$lab/test-ucm.py"
python3 -B "$lab/test-wifi-wait.py"
echo MIEL_AUDIO_HOST_OK
