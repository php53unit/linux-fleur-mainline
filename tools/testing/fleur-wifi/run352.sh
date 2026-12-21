#!/bin/bash
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
base=$(realpath -e "$2")
out=$(realpath -e "$3")
[[ -d "$out" && -z $(ls -A "$out") ]]
cd "$out"
(cd "$archive" && sha256sum -c IMAGES.sha256)
python3 -B "$lab/ready352.py" "$base/boot-b-v351-wifi.img" "$archive/files/boot-b-v65-wifi.img"
mkdir -p v343/vm v343/guest351
cp "$base/v343/vm/virt.dtb" v343/vm/
cp "$base/v343/guest351/miel-observe351.ko" v343/guest351/
cp "$base/once351" .
bash "$lab/check344.sh" "$out" 351
python3 -B "$lab/test352.py"
echo QEMU_V352_OK
