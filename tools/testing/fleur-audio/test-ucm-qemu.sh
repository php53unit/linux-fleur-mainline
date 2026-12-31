#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Проверить реальные команды UCM на виртуальной ALSA-карте.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
build=$(realpath -e "${1:?каталог сборки ядра ARM64}")
userspace=$(realpath -e "${2:?корень ARM64 с BusyBox, alsaucm и ALSA}")
out=$(realpath -e "${3:?пустой каталог результатов}")
test -z "$(ls -A "$out")"
mkdir "$out/module" "$out/stage" "$out/root"
cp "$lab/test-ucm-card.c" "$out/module/miel-ucm-card.c"
echo 'obj-m := miel-ucm-card.o' > "$out/module/Makefile"
ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-} LOCALVERSION= \
    make -s -C "$build" M="$out/module" modules
cp -a "$userspace/." "$out/root/"
cp "$out/module/miel-ucm-card.ko" "$out/root/"
"$lab/stage-ucm.sh" "$out/stage"
cp -a "$out/stage/." "$out/root/"
cat > "$out/root/test-ucm" <<'BATCH'
list _verbs
set _verb HiFi
list _devices
set _enadev Mic
set _disdev Mic
set _enadev Earpiece
set _disdev Earpiece
set _enadev Speaker
set _disdev Speaker
set _verb "Voice Call"
list _devices
set _enadev Mic
set _disdev Mic
set _enadev Earpiece
set _disdev Earpiece
set _enadev Speaker
set _disdev Speaker
set _verb Inactive
BATCH
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mount -t devtmpfs devtmpfs /dev
if /bin/busybox insmod /miel-ucm-card.ko; then
    export LD_LIBRARY_PATH=/lib:/usr/lib/aarch64-linux-gnu
    /usr/bin/alsaucm -c hw:MielMT6781 -b /test-ucm && echo MIEL_UCM_QEMU_OK
fi
/bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
timeout 90 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a53 -m 1024 \
    -nic none -nographic -no-reboot -kernel "$build/arch/arm64/boot/Image" \
    -initrd "$out/initramfs.gz" -append 'console=ttyAMA0 rdinit=/init panic=5' > "$out/qemu.log" 2>&1
grep MIEL_UCM_QEMU_OK "$out/qemu.log"
grep MIEL_VOICE_ROUTE_ON "$out/qemu.log"
grep MIEL_VOICE_ROUTE_OFF "$out/qemu.log"
for device in Mic Earpiece Speaker; do
    grep -Eq "^[[:space:]]*[0-9]+: $device[[:space:]]*$" "$out/qemu.log"
done
if grep -Eq '^[[:space:]]*[0-9]+: (Headphones|HeadsetMic)[[:space:]]*$' "$out/qemu.log"; then
    echo "MIEL_UCM_UNEXPECTED_DEVICE" >&2
    exit 1
fi
