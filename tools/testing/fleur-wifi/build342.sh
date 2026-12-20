# Исходный поставщик остаётся в архиве. Расширяем только рабочую копию.
base342="$archive/slot-b-v53-wifi/src/wmt"
(cd "$base342" && sha256sum --quiet -c - <<'SUMS'
45f4ec2365307a72026d6f51687f6db02427b673cfb84eb0246e42922e5b7130  miel-wmt-memory.c
1f7f3240f17fab393312a9d9a71bf5183e012942d217178413d8512a1be04099  miel-wmt-memory.h
SUMS
)
mkdir wmt342
cp "$base342"/miel-wmt-memory.{c,h} "$lab"/{provider342,lease342}.h wmt342/
echo 'obj-m := miel-wmt-memory.o' >wmt342/Makefile
sed -i 's/^int miel_wmt_memory_get(/static int snapshot342(/
 /^EXPORT_SYMBOL_GPL(miel_wmt_memory_get);/i #include "provider342.h"' wmt342/miel-wmt-memory.c
make -s -C "$KDIR" M="$out/wmt342" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
grep -qw miel_wmt_memory_session wmt342/Module.symvers
grep -qw miel_wmt_memory_get wmt342/Module.symvers
cp wmt342/Module.symvers emi/wmt.symvers
sed -i '/^file \/load-once/a file /wmt342.ko $root/wmt342/miel-wmt-memory.ko 0600 0 0' run-vm.sh
sed -i 's|^insmod /miel-wmt-memory.ko$|insmod /wmt342.ko|' vm-init
