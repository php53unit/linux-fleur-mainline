#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
image=$(realpath -e "${1:?ARM64 Image}")
busybox=$(realpath -e "${2:?статический ARM64 BusyBox}")
out=$(realpath -e "${3:?пустой каталог результатов}")
test -z "$(ls -A "$out")"
mkdir -p "$out/root"/{bin,dev,proc,sys}
cp "$busybox" "$out/root/bin/busybox"
${CROSS_COMPILE:-aarch64-linux-gnu-}gcc -static -O2 -Wall -Wextra -Werror \
	"$lab/test-binder.c" -o "$out/root/test-binder"
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
set -e
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox mkdir -p /dev/binderfs
/bin/busybox mount -t binder binder /dev/binderfs
/test-binder
/bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
mkdir -p "$out/root/dev/binderfs"
(cd "$out/root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
timeout 90 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a53 -m 1024 \
	-nic none -nographic -no-reboot -kernel "$image" -initrd "$out/initramfs.gz" \
	-append 'console=ttyAMA0 rdinit=/init panic=5' > "$out/qemu.log" 2>&1
grep FLEUR_BINDER_QEMU_OK "$out/qemu.log"
