#!/usr/bin/env bash
set -euo pipefail

lab=$(cd "$(dirname "$0")" && pwd)
kernel=$(realpath -e "${1:?kernel build directory required}")
busybox=$(realpath -e "${2:?static ARM64 BusyBox required}")
out=$(realpath -e "${3:?empty output directory required}")
test -z "$(ls -A "$out")"

mkdir -p "$out/root/bin"
cp "$lab"/{md1-ccif.h,md1-ccif-mmio.h,md1-stop.h,test-md1-ccif.c} "$out/"
printf 'obj-m := test-md1-ccif.o\n' > "$out/Makefile"
make -s -C "$kernel" M="$out" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" W=1 KCFLAGS=-Werror modules
cp "$out/test-md1-ccif.ko" "$out/root/"
cp "$busybox" "$out/root/bin/busybox"
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox insmod /test-md1-ccif.ko
exec /bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
firmware=()
if [[ -n ${QEMU_SHARE:-} ]]; then
    firmware=(-L "$QEMU_SHARE")
fi
timeout 50 "${QEMU:-qemu-system-aarch64}" "${firmware[@]}" -machine virt -nic none -cpu cortex-a53 \
    -m 512M -nographic -no-reboot -kernel "$kernel/arch/arm64/boot/Image" \
    -initrd "$out/initramfs.gz" -append 'console=ttyAMA0' > "$out/qemu.log" 2>&1
grep 'MIEL_MD1_CCIF_OK' "$out/qemu.log"
