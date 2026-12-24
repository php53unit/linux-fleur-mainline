#!/bin/bash
# Только имитаторы Fastboot и USB. Гостевые файлы v351 не входят в образ.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
base=$(realpath -e "$2")
out=$(realpath -e "$3")
image=$(realpath -e "$4")
bash "$lab/run353.sh" "$archive" "$base" "$out" "$image"
cd "$out"
python3 -B "$lab/test354.py" "$archive" "$image" "$base/boot-b-v351-wifi.img"
echo QEMU_V368_OK
