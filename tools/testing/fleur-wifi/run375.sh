#!/bin/bash
# Только локальный архив, подмена fastboot, QEMU и псевдотерминал.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
base=$(realpath -e "$2")
out=$(realpath -e "$3")
old=$(realpath -e "$4")
prior=$(realpath -e "$5")
[[ -d "$out" && -z $(ls -A "$out") ]]
cd "$out"
python3 -B "$lab/image375.py" "$prior" "$KDIR/arch/arm64/boot/Image.gz"
image="$out/boot-b-v375-wifi.img"
mkdir vm
bash "$lab/run353.sh" "$archive" "$base" "$out/vm" "$image" 375
cd vm
bash "$lab/guest375.sh"
python3 -B "$lab/test375.py"
python3 -B "$lab/test354.py" "$archive" "$image" "$base/boot-b-v351-wifi.img" "$old" "$prior"
bash "$lab/reboot373.sh" "$image" "$PWD/v343/vm/virt.dtb"
cd "$out"
sha256sum -c SHA256SUMS
echo QEMU_V375_OK
