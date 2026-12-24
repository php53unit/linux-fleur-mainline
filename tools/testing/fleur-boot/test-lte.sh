#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# На QEMU virt нет MT6781. До регистрации поставщика модем должен оставаться выключенным.
set -euo pipefail
kernel=$(realpath -e "${1:?Image ARM64}")
bundle=$(realpath -e "${2:?каталог boot-6.18.71-fleur}")
busybox=$(realpath -e "${3:?статический BusyBox ARM64}")
out=${4:?новый каталог для теста}
test ! -e "$out"
mkdir -p "$out/root"/{bin,dev,sys,proc}
cp "$busybox" "$out/root/bin/busybox"
cp "$bundle"/{fleur-ccci.ko,fleur-md1-provider.ko} "$out/root/"
cat > "$out/root/init" <<'INIT'
#!/bin/busybox sh
set -e
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mount -t devtmpfs devtmpfs /dev
test ! -d /sys/module/fleur_ccci
test ! -d /sys/module/fleur_md1_provider
# Не принимаем ошибку линковки за штатный отказ на неподдерживаемой плате.
for mod in fleur-md1-provider fleur-ccci; do
    if /bin/busybox insmod "/$mod.ko" 2>/reason; then
        exit 1
    fi
    /bin/busybox cat /reason
    case "$mod" in
        fleur-md1-provider) /bin/busybox grep -q "No such device" /reason ;;
        fleur-ccci) /bin/busybox grep -q "not supported" /reason ;;
    esac
done
test ! -d /sys/kernel/ccci
test ! -c /dev/ccci_ioctl0
echo FLEUR_LTE_GUARD_OK
exec /bin/busybox poweroff -f
INIT
chmod +x "$out/root/init"
(cd "$out/root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
timeout 100 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a76 -nic none \
    -m 768 -nographic -no-reboot -kernel "$kernel" -initrd "$out/initramfs.gz" \
    -append 'console=ttyAMA0 panic=-1' > "$out/qemu.log" 2>&1
grep -F 'fleur-ccci: platform provider unavailable, startup skipped' "$out/qemu.log"
grep -F FLEUR_LTE_GUARD_OK "$out/qemu.log"
if grep -E 'Unknown symbol|disagrees about version|Kernel panic|BUG:|Oops:' "$out/qemu.log"; then
    exit 1
fi
