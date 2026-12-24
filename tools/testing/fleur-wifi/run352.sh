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
[[ $# == 3 || $# == 4 || $# == 5 ]]
image="$base/boot-b-v351-wifi.img"
version=351
if [[ $# -ge 4 ]]; then
    image=$4
    version=${5:-367}
fi
python3 -B "$lab/ready352.py" "$image" "$archive/files/boot-b-v65-wifi.img" --image-version "$version"
mkdir -p v343/vm v343/guest351
cp "$base/v343/vm/virt.dtb" v343/vm/
cp "$base/v343/guest351/miel-observe351.ko" v343/guest351/
cp "$base/once351" .
protocol=351
if [[ $version == 375 ]]; then protocol=375; fi
bash "$lab/check344.sh" "$out" "$protocol"
python3 -B "$lab/test352.py" "$protocol"
echo QEMU_V352_OK
