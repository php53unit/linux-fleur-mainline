v7="$archive/slot-b-v18-wifi-emi-v7/src"
(cd "$v7" && sha256sum --quiet -c - <<'SUMS'
35f2b4599a47c16a65f19a810c8c62174939a1b116927c222159e429e85e5c5e  miel-emi-read.c
ac954f7345a9d477d5f0b41a276096c6138f91a0efaa03983730d7ed2f578d2d  read.h
ffa0168875fa5ec0d0471a7f73d3371b3bf8f8b200eb422f131a7f4faced5411  slot-b.h
6b4d229c5b6f8788eb135e04b69d9cd2546420db03676ac19921856f121bd28e  board.h
1f7f3240f17fab393312a9d9a71bf5183e012942d217178413d8512a1be04099  miel-wmt-memory.h
SUMS
)
for dir in native340 guest340; do
    mkdir "$dir"
    cp "$lab/miel-preflight339.c" "$dir/miel-preflight340.c"
    cp "$lab/emi340.h" "$v7"/{read.h,miel-wmt-memory.h} "$dir/"
    printf 'obj-m := miel-preflight340.o\nccflags-y += -DEMI340\n' >"$dir/Makefile"
    if [[ "$dir" == native340 ]]; then
        cp "$v7"/{board.h,slot-b.h} "$dir/"
        sed -n '/^#define MPU_PATH/p; /^static bool property_is/,/^\/\* sysfs/{ /^\/\* sysfs/!p; }' "$v7/miel-emi-read.c" >"$dir/board340.inc"
    else
        cp "$lab/virt340.h" "$dir/"
        echo 'ccflags-y += -DVIRT340' >>"$dir/Makefile"
    fi
    make -s -C "$KDIR" M="$out/$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$out/emi/wmt.symvers" modules
    aarch64-linux-gnu-objdump -dr "$dir/miel-preflight340.ko" >"$dir/dis"
done
grep -q __arm_smccc_smc native340/dis
if grep -Eq '\s(smc|hvc)\s|smccc' guest340/dis; then exit 1; fi
sed 's|/run/miel-v19/wlan_drv_gen4m.ko|/miel-preflight340.ko|;s/GEN4M_INIT/V19_VM_PREFLIGHT340/' src/lab/once.c >once340.c
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror once340.c -o once340
sed -i '/^file \/load-once/a file /once340 $root/once340 0700 0 0\nfile /miel-preflight340.ko $root/guest340/miel-preflight340.ko 0600 0 0' run-vm.sh
sed -i '/^test ! -d \/sys\/module\/miel_preflight339/a rc=0; /once340 || rc=$?; test "$rc" = 13\ntest ! -d /sys/module/miel_preflight340' vm-init
sed -i '/^V19_VM_PREFLIGHT339/a MIEL19 V340 cases=12 regions=18,27,29 passes=2 writes=0 power=denied\nV19_VM_PREFLIGHT340 errno=13' expected.txt
