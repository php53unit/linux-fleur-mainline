#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Проверяет стек Linux и кодек STP в ARM64 QEMU. Физического BTIF в virt нет.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
image=$(realpath -e "${1:?ARM64 Image}")
busybox=$(realpath -e "${2:?статический ARM64 BusyBox}")
qemu=${3:-qemu-system-aarch64}
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir -p "$out/root"/{bin,dev,proc,sys}
cp "$busybox" "$out/root/bin/busybox"
for test in test-kernel411 test-stp411; do
    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror "$lab/$test.c" -o "$out/root/$test"
done
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/test-stp411 && /test-kernel411 && echo MIEL_BT_QEMU_OK
/bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root" && find . -print0 | cpio --null -o --format=newc 2>/dev/null | gzip -n > "$out/init.gz")
timeout 120 "$qemu" -machine virt -cpu cortex-a53 -smp 2 -m 512 -nodefaults \
    -nic none -nographic -serial stdio -monitor none -no-reboot \
    -kernel "$image" -initrd "$out/init.gz" -append 'console=ttyAMA0 rdinit=/init panic=-1' > "$out/log" 2>&1 || {
    cat "$out/log"; exit 1;
}
grep -E 'MIEL_(STP411|BT_KERNEL|BT_QEMU)_OK' "$out/log"
grep -q MIEL_BT_QEMU_OK "$out/log" || { cat "$out/log"; exit 1; }
