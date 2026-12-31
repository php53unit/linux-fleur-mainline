#!/usr/bin/env bash
# Проверка RTC без доступа к PMIC.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$lab/../../.." && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir -p "$out/linux/mfd/mt6397"
for header in delay.h platform_device.h rtc.h jiffies.h mutex.h regmap.h; do
    : > "$out/linux/$header"
done
cp "$root/include/linux/mfd/mt6397/rtc.h" "$out/linux/mfd/mt6397/rtc.h"
${CC:-cc} -std=gnu11 -Wall -Wextra -Werror -Wno-unused-parameter \
    -I "$out" "$lab/test-rtc.c" -o "$out/test-rtc"
"$out/test-rtc"
