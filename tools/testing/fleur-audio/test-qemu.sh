#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Требуется ARM64 Image с SND_DUMMY=y и встроенным PL011.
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
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/test-lineout && /test-amp && /test-pcm && echo MIEL_AUDIO_QEMU_OK
/bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
timeout 90 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a53 -m 1024 \
    -nic none -nographic -no-reboot -kernel "$image" -initrd "$out/initramfs.gz" \
    -append 'console=ttyAMA0 rdinit=/init panic=5' > "$out/qemu.log" 2>&1
grep MIEL_AUDIO_QEMU_OK "$out/qemu.log"
