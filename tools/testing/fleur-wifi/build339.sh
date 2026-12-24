mkdir preflight
cp "$lab/miel-preflight339.c" preflight/
echo 'obj-m := miel-preflight339.o' >preflight/Makefile
make -s -C "$KDIR" M="$out/preflight" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
ko=preflight/miel-preflight339.ko
aarch64-linux-gnu-nm -u "$ko" >preflight/imports
if grep -Eq 'smccc|ioremap|regulator_|clk_prepare|reset_control|request_irq|dma_alloc|mbox_send' preflight/imports; then exit 1; fi
# Один системный вызов исключает повторный запуск после ожидаемого отказа.
sed 's|/run/miel-v19/wlan_drv_gen4m.ko|/miel-preflight339.ko|;s/GEN4M_INIT/V19_VM_PREFLIGHT339/' src/lab/once.c >once339.c
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror once339.c -o once339
cp "$lab/fixture339.py" .
cp "$archive/slot-b-v65-wifi-boot/files/checked-merged.dtb" v65.dtb
sed -i '/^file \/load-once/a file /once339 $root/once339 0700 0 0\nfile /miel-preflight339.ko $root/preflight/miel-preflight339.ko 0600 0 0
/^python3 vm-memory.py/a python3 "$root/fixture339.py" "$root/v65.dtb" virt.dtb' run-vm.sh
sed -i '/^\/chain336$/a rc=0; /once339 || rc=$?; test "$rc" = 13\ntest ! -d /sys/module/miel_preflight339' vm-init
sed -i '/^V19_VM_PASS=1/i MIEL19 V339 virt mem=0 invalid=11 stop=axi power=untouched\nMIEL19 V339 bad mem=0 invalid=1 stop=reset12 power=untouched\nMIEL19 V339 v65 mem=0 invalid=0 stop=emi-owner-unverified power=untouched\nV19_VM_PREFLIGHT339 errno=13' expected.txt
