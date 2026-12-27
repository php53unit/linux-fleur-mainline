#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Без --flash выполняет только проверки. Слот и загрузку не переключает.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
stop() { echo "MIEL411_STOP $1" >&2; exit 1; }
[[ $# == 5 || $# == 4 ]] || stop 'usage: SERIAL IMAGE SHA256 RECOVERY [--flash]'
serial=$1 image=$2 digest=$3 recovery=$4
mode=${5:---check}
[[ $mode == --check || $mode == --flash ]] || stop mode
[[ $serial =~ ^[a-zA-Z0-9_.-]+$ && $serial != -* ]] || stop serial
[[ $digest =~ ^[a-f0-9]{64}$ ]] || stop digest
[[ -f $image && -f $recovery ]] || stop files
[[ $(sha256sum "$image" | cut -d' ' -f1) == "$digest" ]] || stop image-hash
# Проверенный предыдущий звуковой образ служит кандидатом для отката.
[[ $(sha256sum "$recovery" | cut -d' ' -f1) == eaf735202e41a33da8bf742836a3f289c8adcac589f44a48949d1d3e6d46aeb1 ]] || stop recovery-hash
[[ $(stat -c %s "$image") -le 67108864 && $(stat -c %s "$image") -gt 0 ]] || stop image-size
sh "$lab/../fleur-wifi/fastboot353.sh" "$serial"
if [[ $mode == --check ]]; then
    echo MIEL411_CHECK_OK
    exit 0
fi
# Единственная запись на устройство. При ошибке не перезапускаем телефон.
fastboot -s "$serial" flash boot_b "$image"
echo MIEL411_FLASH_OK
