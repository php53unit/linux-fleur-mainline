#!/bin/bash
# Только QEMU и локальные файлы. Образ собирается отдельно от тестовых добавок.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
base=$(realpath -e "$2")
out=$(realpath -e "$3")
prior=$(realpath -e "$4")
[[ -d "$out" && -z $(ls -A "$out") ]]
cd "$out"
python3 -B "$lab/image373.py" "$prior"
image="$out/boot-b-v373-wifi.img"
sha256sum -c SHA256SUMS
mkdir vm
bash "$lab/run353.sh" "$archive" "$base" "$out/vm" "$image" 373
cd vm
python3 -B "$lab/test354.py" "$archive" "$image" "$base/boot-b-v351-wifi.img" "$prior"
bash "$lab/reboot373.sh" "$image" "$PWD/v343/vm/virt.dtb"
cd "$out"
sha256sum -c SHA256SUMS
echo QEMU_V373_OK
