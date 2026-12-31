#!/bin/bash
# Локальные архивы и QEMU без подключения USB и дисков.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
base=$(realpath -e "$1")
prior=$(realpath -e "$2")
out=$(realpath -e "$3")
archive=$(realpath -e "$4")
v367=$(realpath -e "$5")
v373=$(realpath -e "$6")
[[ -d "$out" && -z $(ls -A "$out") ]]
version=377
legacy=("$v367" "$v373")
if [[ $# == 8 ]]; then
    version=378
    legacy+=("$(realpath -e "$7")")
    grep -Fxq 'region=31 sa=0x0 ea=0x3ffff apc0=0x00000000 apc1=0x00000000' "$8"
    grep -q 'calls=8 result=control_match reason=exact' "$8"
elif [[ $# != 6 ]]; then
    exit 1
fi
cd "$out"
mkdir pwrap
cp "$base"/v343/pwrap/*.h pwrap/
bash "$lab/module377.sh" "$base" "$out/native" native "$version"
python3 -B "$lab/image377.py" "$prior" native/miel-observe351.ko "$version"
image="$out/boot-b-v$version-wifi.img"
python3 -B "$lab/ready352.py" "$image" "$archive/files/boot-b-v65-wifi.img" --image-version "$version"
for model in 0 1 2 3 4; do
    dir=$out/model$model
    bash "$lab/module377.sh" "$base" "$dir" "$model" "$version"
    cat >extra.list <<LIST
file /test344 $lab/test344 0700 0 0
file /test351 $lab/test377 0700 0 0
file /guest351.ko $dir/miel-observe351.ko 0600 0 0
file /once351 $base/once351 0700 0 0
LIST
    "$KDIR/usr/gen_init_cpio" -t 1797379200 extra.list | gzip -n >extra.gz
    cat ram344.gz extra.gz >vm.gz
    log="$dir/B.log"
    timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
        -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
        -kernel Image344 -machine virt,gic-version=3 -dtb "$base/v343/vm/virt.dtb" -initrd vm.gz \
        -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/test344 androidboot.slot_suffix=_b' >"$log" 2>&1
    grep -E "V(376|378) model=$model " "$log"
    grep -q V377_REPORT_OK "$log"
    grep -q V344_B_OK "$log"
    grep -q 'reboot: Power down' "$log"
    if grep -E 'V344_ABORT|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' "$log"; then exit 1; fi
done
python3 -B "$lab/compare$version.py"
mkdir fixture
cp "$lab"/{cases353,fastboot353.sh,slots369.sh} fixture/
install -m 700 "$lab/mock353" fixture/fastboot
python3 -B "$lab/test354.py" "$archive" "$image" "$base/boot-b-v351-wifi.img" "${legacy[@]}" "$prior"
sha256sum -c SHA256SUMS
echo "QEMU_V${version}_OK"
