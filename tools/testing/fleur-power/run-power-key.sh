#!/usr/bin/env bash
# Проверка обработчика из собранного дерева PWRAP, без доступа к PMIC.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
src=$(realpath -e "${1:?каталог pwrap с power-key.h}")
kernel=$(realpath -e "${2:?каталог сборки ядра}")
busybox=$(realpath -e "${3:?статический BusyBox ARM64}")
out=$(realpath -e "${4:?пустой каталог проверки}")
test -z "$(ls -A "$out")"
mkdir -p "$out/root/bin"
cp "$src/power-key.h" "$lab/test-power-key.c" "$out/"
printf 'obj-m := test-power-key.o\n' > "$out/Makefile"
keys=0
if grep -q '^#ifndef MIEL_KEY_TEST' "$out/power-key.h"; then
    echo 'ccflags-y += -DMIEL_KEY_TEST' >> "$out/Makefile"
    keys=1
fi
make -s -C "$kernel" M="$out" ARCH=arm64 CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" W=1 KCFLAGS=-Werror modules
cp "$out/test-power-key.ko" "$out/root/"
cp "$busybox" "$out/root/bin/busybox"
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox insmod /test-power-key.ko
exec /bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
firmware=()
if [[ -n ${QEMU_SHARE:-} ]]; then
    firmware=(-L "$QEMU_SHARE")
fi
timeout 50 "${QEMU:-qemu-system-aarch64}" "${firmware[@]}" -machine virt -nic none -cpu cortex-a53 \
    -m 512M -nographic -no-reboot -kernel "${KEY_TEST_IMAGE:-$kernel/arch/arm64/boot/Image}" \
    -initrd "$out/initramfs.gz" -append 'console=ttyAMA0' > "$out/qemu.log" 2>&1
grep 'MIEL_POWER_SHORT_OK' "$out/qemu.log"
grep 'MIEL_POWER_TEST_OK' "$out/qemu.log"
if (( keys )); then
    grep 'MIEL_VOLUME_TEST_OK' "$out/qemu.log"
fi
! grep -Eq 'BUG:|WARNING:|Unknown symbol|Internal error|Call trace:|Kernel panic' "$out/qemu.log" || exit 1
