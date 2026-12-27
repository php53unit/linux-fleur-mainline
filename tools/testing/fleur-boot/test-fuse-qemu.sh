#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Модуль из того же дерева, для уже собранного ядра Miel без FUSE.
set -euo pipefail
kernel=$(realpath -e "${1:?каталог сборки}")
busy=$(realpath -e "${2:?BusyBox ARM64}")
out=$(realpath -m "${3:?новый каталог}")
src=$(realpath -e "$(dirname "$0")/../../..")
test "$(realpath -e "$kernel/source")" = "$src"
test "$(cat "$kernel/include/config/kernel.release")" = 6.18.71-fleur
for option in MODULES FS_POSIX_ACL FS_IOMAP; do
    grep -qx "CONFIG_$option=y" "$kernel/.config"
done
grep -qx '# CONFIG_FUSE_FS is not set' "$kernel/.config"
mkdir "$out"
mkdir -p "$out/mod" "$out/root"/{bin,dev,proc,sys,control}
cp "$src"/fs/fuse/{*.c,*.h,Makefile} "$out/mod/"
make -s -C "$kernel" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION= \
    M="$out/mod" CONFIG_FUSE_FS=m W=1 KCFLAGS=-Werror -j4 modules
cp "$out/mod/fuse.ko" "$out/root/"
cp "$busy" "$out/root/bin/busybox"
cat >"$out/root/init" <<'INIT'
#!/bin/busybox sh
b=/bin/busybox
fail() { echo FLEUR_FUSE_FAILED; $b poweroff -f; exit 1; }
$b mount -t devtmpfs devtmpfs /dev || fail
$b mount -t proc proc /proc || fail
$b mount -t sysfs sysfs /sys || fail
test ! -e /dev/fuse || fail
$b insmod /fuse.ko || fail
test -c /dev/fuse || fail
$b grep -qw fuse /proc/filesystems || fail
$b mount -t fusectl fusectl /control || fail
exec 4<>/dev/fuse || fail
exec 4>&-
$b umount /control || fail
$b rmmod fuse || fail
test ! -e /dev/fuse || fail
echo FLEUR_FUSE_OK
$b poweroff -f
INIT
chmod 755 "$out/root/init"
(cd "$out/root"; find . -print0 | cpio -0 -o -H newc --quiet | gzip -n > "$out/init.gz")
timeout 60 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a76 -m 768 -nic none \
    -nographic -no-reboot -monitor none -kernel "$kernel/arch/arm64/boot/Image" \
    -initrd "$out/init.gz" -append 'console=ttyAMA0 rdinit=/init panic=-1' >"$out/log" 2>&1
! grep -Eq 'BUG:|WARNING:|Kernel panic|Call trace:|FLEUR_FUSE_FAILED' "$out/log" || exit 1
grep -F FLEUR_FUSE_OK "$out/log"
sha256sum "$out/mod/fuse.ko"
