#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Для ядра без SND_DUMMY четвёртым аргументом передайте каталог сборки.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
image=$(realpath -e "${1:?ARM64 Image}")
busybox=$(realpath -e "${2:?статический ARM64 BusyBox}")
out=$(realpath -e "${3:?пустой каталог результатов}")
test -z "$(ls -A "$out")"
mkdir -p "$out/root"/{bin,dev,proc,sys}
cp "$busybox" "$out/root/bin/busybox"
${CROSS_COMPILE:-aarch64-linux-gnu-}gcc -static -O2 -Wall -Wextra -Werror \
    "$lab/test-pcm.c" -o "$out/root/test-pcm"
for test in test-lineout test-amp; do
    ${CROSS_COMPILE:-aarch64-linux-gnu-}gcc -std=c11 -static -O2 -Wall -Wextra -Werror \
        "$lab/$test.c" -o "$out/root/$test"
done
if [[ -n ${4:-} ]]; then
    k=$(realpath -e "$4")
    test "$(realpath -e "$k/arch/arm64/boot/Image")" = "$image"
    test -s "$k/Module.symvers"
    # Тестовая звуковая карта остаётся только в initramfs гостя.
    mkdir "$out/dummy"
    cp "$k/source/sound/drivers/dummy.c" "$out/dummy/"
    echo 'obj-m := dummy.o' > "$out/dummy/Makefile"
    make -s -C "$k" M="$out/dummy" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" LOCALVERSION= modules
    cp "$out/dummy/dummy.ko" "$out/root/"
fi
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
if [ -f /dummy.ko ]; then
    /bin/busybox insmod /dummy.ko || /bin/busybox poweroff -f
fi
/test-lineout && /test-amp && /test-pcm && echo MIEL_AUDIO_QEMU_OK
/bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
timeout 90 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a53 -m 1024 \
    -nic none -nographic -no-reboot -kernel "$image" -initrd "$out/initramfs.gz" \
    -append 'console=ttyAMA0 rdinit=/init panic=5' > "$out/qemu.log" 2>&1
grep MIEL_AUDIO_QEMU_OK "$out/qemu.log"
