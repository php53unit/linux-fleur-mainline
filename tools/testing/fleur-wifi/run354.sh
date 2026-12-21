#!/bin/bash
# Гость и ПК используют имитаторы транспорта, без физического USB.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
base=$(realpath -e "$2")
out=$(realpath -e "$3")
bash "$lab/run353.sh" "$archive" "$base" "$out"
cd "$out"
python3 -B "$lab/test354.py" "$archive" "$base/boot-b-v351-wifi.img"
echo QEMU_V354_OK
