#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Используем функции из того же дерева, из которого собран модуль Gen4m.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
kit=$(realpath -e "$1")
bb=$(realpath -e "$2")
out=$(realpath -m "$3")
kernel="$kit/build"
src="$kit/external/check/vendor/mediatek/kernel_modules/connectivity/wlan/core/gen4m/os/linux"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
mkdir "$out"
mkdir "$out/mod" "$out/root" "$out/root/dev"
cp "$here/model-gen4m-7.4.c" "$out/mod/model.c"
echo 'obj-m := model.o' > "$out/mod/Makefile"
sed -n '/^static bool miel_hif_pending(/,/^int hif_thread(/{ /^int hif_thread(/!p; }' \
    "$src/gl_kal.c" > "$out/mod/wait.inc"
sed -n '/^static void miel_cmd_rejected(/,/^static uint8_t kalGetSwAmsduNum(/{ /^static uint8_t kalGetSwAmsduNum(/!p; }' \
    "$src/hif/common/kal_pdma.c" > "$out/mod/cmd.inc"
make -s -C "$kernel" M="$out/mod" W=1 KCFLAGS=-Werror modules
cp "$bb" "$out/root/busybox"
cp "$out/mod/model.ko" "$out/root/"
cat > "$out/root/init" <<'INIT'
#!/busybox sh
/busybox mount -t devtmpfs devtmpfs /dev
if /busybox insmod /model.ko; then echo GEN4M_TEST_OK; fi
/busybox poweroff -f
INIT
chmod 700 "$out/root/init"
(cd "$out/root" && find . -print0 | cpio --null -o -H newc --quiet | gzip -n > "$out/init.gz")
timeout 80 "${QEMU:-qemu-system-aarch64}" -machine virt -cpu cortex-a76 -smp 2 -m 768 \
    -nic none -nographic -monitor none -no-reboot -icount shift=3,align=off,sleep=off \
    -kernel "$kernel/arch/arm64/boot/Image" -initrd "$out/init.gz" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1' > "$out/log" 2>&1
grep GEN4M_ "$out/log"
for marker in GEN4M_WAIT_OK GEN4M_CMD_OK GEN4M_TEST_OK; do
    grep -q "$marker" "$out/log"
done
if grep -Eq 'BUG:|WARNING:|Call trace:|Unknown symbol|Kernel panic|GEN4M_FAIL' "$out/log"; then exit 1; fi
