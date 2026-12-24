#!/bin/bash
# Только QEMU и PTY, без доступа к USB и накопителям.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
boot=$(realpath -e "$2")
prior=$(realpath -e "$3")
out=$(realpath -e "$4")
archive=$(realpath -e "$5")
legacy=("$base/boot-b-v351-wifi.img")
for path in "${@:6}"; do legacy+=("$(realpath -e "$path")"); done
[[ $# == 28 && -d "$out" && -z $(ls -A "$out") ]]
cd "$out"
bash "$lab/build401.sh" "$base" "$boot" "$out/pwrap" pwrap
PWRAP_SYMVERS="$out/pwrap/src/pwrap/Module.symvers" \
    bash "$lab/build401.sh" "$base" "$boot" "$out/native" native
bash "$lab/build401.sh" "$base" "$boot" "$out/guest" guest
python3 -B "$lab/image401.py" "$prior" "$out/native/conn401.ko" \
    "$out/pwrap/miel-pwrap.ko"
image="$out/boot-b-v401-wifi.img"
python3 -B "$lab/ready352.py" "$image" "$archive/files/boot-b-v65-wifi.img" --image-version 401
python3 -B "$lab/symbols401.py" "$KDIR" ram344.gz
mkdir -p pwrap
cp "$base"/v343/pwrap/*.h pwrap/
bash "$lab/module377.sh" "$base" "$out/model" 0 378
cat >extra.list <<LIST
file /test344 $lab/test344 0700 0 0
file /test351 $lab/test401 0700 0 0
file /guest351.ko $out/model/miel-observe351.ko 0600 0 0
file /once351 $base/once351 0700 0 0
file /mock401.ko $out/guest/conn401.ko 0600 0 0
LIST
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra.list | gzip -n >extra.gz
cat ram344.gz extra.gz >vm.gz
for mode in B DUPLICATE; do
    flags=androidboot.slot_suffix=_b
    if [[ $mode == DUPLICATE ]]; then flags="$flags $flags duplicate344"; fi
    timeout -k 3 150 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image344 -machine virt,gic-version=3 -dtb "$base/v343/vm/virt.dtb" \
        -initrd vm.gz -append "console=ttyAMA0 panic=-1 mem=8192M rdinit=/test344 $flags" \
        >"$mode.log" 2>&1
    grep "V344_${mode}_OK" "$mode.log"
    grep -q 'reboot: Power down' "$mode.log"
    if grep -E 'V344_ABORT|Unknown symbol|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' "$mode.log"; then exit 1; fi
done
grep V401_REPORT_OK B.log
python3 -B "$lab/compare401.py"
mkdir fixture
cp "$lab"/{cases353,fastboot353.sh,slots369.sh} fixture/
install -m 700 "$lab/mock353" fixture/fastboot
python3 -B "$lab/test354.py" "$archive" "$image" "${legacy[@]}" "$prior"
sha256sum -c SHA256SUMS
echo QEMU_V401_OK
