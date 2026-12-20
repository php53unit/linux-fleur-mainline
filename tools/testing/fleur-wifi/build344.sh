#!/bin/bash
set -euo pipefail
umask 077
mode=${4:-344}
[[ "$mode" == 344 || "$mode" == 345 || "$mode" == 346 ]]
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
work=$(realpath -e "$2")
out=$(realpath -e "$3")
[[ -d "$out" && -z $(ls -A "$out") ]]
mkdir "$out/v343"
bash "$lab/build264.sh" "$archive" "$work" "$out/v343" 343
cd "$out"
cp "$lab/diag344" .
dash -n diag344
sed 's/V19_VM_PREFLIGHT343/MIEL344/' v343/once343.c >once344.c
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror once344.c -o once344
python3 "$lab/image344.py" "$archive/slot-b-v65-wifi-boot/files/boot-b-v65-wifi.img" v343 "$mode"
sha256sum -c SHA256SUMS
bash "$lab/check344.sh" "$out" "$mode"
