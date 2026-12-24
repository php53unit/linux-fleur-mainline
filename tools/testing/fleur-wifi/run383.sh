#!/bin/bash
# Только QEMU и PTY, без доступа к USB и накопителям.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
xiaomi=$(realpath -e "$1")
base=$(realpath -e "$2")
boot=$(realpath -e "$3")
prior=$(realpath -e "$4")
out=$(realpath -e "$5")
archive=$(realpath -e "$6")
legacy=("$base/boot-b-v351-wifi.img")
for path in "${@:7}"; do legacy+=("$(realpath -e "$path")"); done
[[ $# == 11 && -d "$out" && -z $(ls -A "$out") ]]
cd "$out"
python3 -B "$lab/source383.py" "$xiaomi"
bash "$lab/build383.sh" "$base" "$boot" "$out/native" native
bash "$lab/build383.sh" "$base" "$boot" "$out/guest" guest
python3 -B "$lab/image383.py" "$prior" \
    "$out/native/kit/consys/miel-consys-preflight.ko" \
    "$out/native/kit/spm/miel-spm-diag.ko" "$out/native/passive383.ko"
image="$out/boot-b-v383-wifi.img"
python3 -B "$lab/ready352.py" "$image" "$archive/files/boot-b-v65-wifi.img" --image-version 383
python3 -B "$lab/symbols383.py" "$KDIR" ram344.gz
mkdir pwrap
cp "$base"/v343/pwrap/*.h pwrap/
bash "$lab/module377.sh" "$base" "$out/model" 0 378
cat >extra.list <<LIST
file /test344 $lab/test344 0700 0 0
file /test351 $lab/test383 0700 0 0
file /guest351.ko $out/model/miel-observe351.ko 0600 0 0
file /once351 $base/once351 0700 0 0
file /mock383.ko $out/guest/passive383.ko 0600 0 0
LIST
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra.list | gzip -n >extra.gz
cat ram344.gz extra.gz >vm.gz
for mode in B DUPLICATE; do
    flags=androidboot.slot_suffix=_b
    if [[ $mode == DUPLICATE ]]; then flags="$flags $flags duplicate344"; fi
    timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image344 -machine virt,gic-version=3 -dtb "$base/v343/vm/virt.dtb" \
        -initrd vm.gz -append "console=ttyAMA0 panic=-1 mem=8192M rdinit=/test344 $flags" \
        >"$mode.log" 2>&1
    grep "V344_${mode}_OK" "$mode.log"
    grep -q 'reboot: Power down' "$mode.log"
    if grep -E 'V344_ABORT|Unknown symbol|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' "$mode.log"; then exit 1; fi
done
grep V383_REPORT_OK B.log
python3 -B "$lab/compare383.py"
mkdir fixture
cp "$lab"/{cases353,fastboot353.sh,slots369.sh} fixture/
install -m 700 "$lab/mock353" fixture/fastboot
python3 -B "$lab/test354.py" "$archive" "$image" "${legacy[@]}" "$prior"
sha256sum -c SHA256SUMS
echo QEMU_V383_OK
