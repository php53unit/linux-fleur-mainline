#!/bin/bash
set -euo pipefail
umask 077
mode=${4:-344}
[[ "$mode" == 344 || "$mode" == 345 || "$mode" == 346 || "$mode" == 347 || "$mode" == 348 || "$mode" == 351 ]]
lab=$(cd "$(dirname "$0")" && pwd)
archive=$(realpath -e "$1")
work=$(realpath -e "$2")
out=$(realpath -e "$3")
[[ -d "$out" && -z $(ls -A "$out") ]]
mkdir "$out/v343"
bash "$lab/build264.sh" "$archive" "$work" "$out/v343" 343
cd "$out"
cp "$lab/diag344" .
if [[ "$mode" == 348 ]]; then source "$lab/build348.sh"; fi
dash -n diag344
sed 's/V19_VM_PREFLIGHT343/MIEL344/' v343/once343.c >once344.c
if [[ "$mode" == 347 || "$mode" == 348 || "$mode" == 351 ]]; then
    # Запрашиваем только чтение, сохраняя проверки выбранного профиля и сеанса WMT.
    sed -i 's/fd, "", 0/fd, "confirm_read=1", 0/' once344.c
    grep -q 'SYS_finit_module, fd, "confirm_read=1", 0' once344.c
fi
if [[ "$mode" == 351 ]]; then source "$lab/build351.sh"; fi
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror once344.c -o once344
python3 "$lab/image344.py" "$archive/slot-b-v65-wifi-boot/files/boot-b-v65-wifi.img" v343 "$mode"
sha256sum -c SHA256SUMS
bash "$lab/check344.sh" "$out" "$mode"
