v7="$archive/slot-b-v18-wifi-emi-v7/src"
(cd "$v7" && sha256sum --quiet -c - <<'SUMS'
35f2b4599a47c16a65f19a810c8c62174939a1b116927c222159e429e85e5c5e  miel-emi-read.c
ac954f7345a9d477d5f0b41a276096c6138f91a0efaa03983730d7ed2f578d2d  read.h
ffa0168875fa5ec0d0471a7f73d3371b3bf8f8b200eb422f131a7f4faced5411  slot-b.h
6b4d229c5b6f8788eb135e04b69d9cd2546420db03676ac19921856f121bd28e  board.h
1f7f3240f17fab393312a9d9a71bf5183e012942d217178413d8512a1be04099  miel-wmt-memory.h
SUMS
)
if [[ "$mode" == 342 || "$mode" == 343 ]]; then source "$lab/build342.sh"; fi
for dir in "native$mode" "guest$mode"; do
    mkdir "$dir"
    cp "$lab/miel-preflight339.c" "$dir/miel-preflight${mode}.c"
    cp "$lab/emi340.h" "$v7"/{read.h,miel-wmt-memory.h} "$dir/"
    printf 'obj-m := miel-preflight%s.o\nccflags-y += -DEMI340\n' "$mode" >"$dir/Makefile"
    if [[ "$mode" == 341 ]]; then
        cp "$lab"/{context341,owner341}.h "$dir/"
        echo 'ccflags-y += -DEMI341' >>"$dir/Makefile"
    elif [[ "$mode" == 342 || "$mode" == 343 ]]; then
        cp "$lab"/{context341,owner342,lease342}.h "$dir/"
        echo 'ccflags-y += -DEMI342' >>"$dir/Makefile"
    fi
    if [[ "$mode" == 343 ]]; then
        cp "$lab"/{gps-api343,gps343,virt343}.h "$dir/"
        echo 'ccflags-y += -DGPS343' >>"$dir/Makefile"
    fi
    if [[ "$dir" == native* ]]; then
        cp "$v7"/{board.h,slot-b.h} "$dir/"
        sed -n '/^#define MPU_PATH/p; /^static bool property_is/,/^\/\* sysfs/{ /^\/\* sysfs/!p; }' "$v7/miel-emi-read.c" >"$dir/board340.inc"
    else
        cp "$lab/virt340.h" "$dir/"
        echo 'ccflags-y += -DVIRT340' >>"$dir/Makefile"
    fi
    make -s -C "$KDIR" M="$out/$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$out/emi/wmt.symvers" modules
    aarch64-linux-gnu-objdump -dr "$dir/miel-preflight${mode}.ko" >"$dir/dis"
done
grep -q __arm_smccc_smc "native$mode/dis"
if grep -Eq '\s(smc|hvc)\s|smccc' "guest$mode/dis"; then exit 1; fi
sed "s|/run/miel-v19/wlan_drv_gen4m.ko|/miel-preflight$mode.ko|;s/GEN4M_INIT/V19_VM_PREFLIGHT$mode/" src/lab/once.c >"once$mode.c"
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror "once$mode.c" -o "once$mode"
sed -i "/^file \/load-once/a file /once$mode \$root/once$mode 0700 0 0\nfile /miel-preflight$mode.ko \$root/guest$mode/miel-preflight$mode.ko 0600 0 0" run-vm.sh
if [[ "$mode" == 341 ]]; then
    sed -i '/^insmod \/miel-wmt-memory.ko/a rc=0; /once341 || rc=$?; test "$rc" = 16\ntest ! -d /sys/module/miel_preflight341' vm-init
elif [[ "$mode" == 342 || "$mode" == 343 ]]; then
    sed -i "/^insmod \/wmt342.ko/a rc=0; /once$mode || rc=\$?; test \"\$rc\" = 13\ntest ! -d /sys/module/miel_preflight$mode" vm-init
    if aarch64-linux-gnu-nm -u wmt342/*.ko "native$mode"/*.ko "guest$mode"/*.ko | grep -E '__request_region|__release_region|iomem_resource'; then exit 1; fi
else
    sed -i '/^test ! -d \/sys\/module\/miel_preflight339/a rc=0; /once340 || rc=$?; test "$rc" = 13\ntest ! -d /sys/module/miel_preflight340' vm-init
fi
sed -i "/^V19_VM_PREFLIGHT339/a MIEL19 V340 cases=12 regions=18,27,29 passes=2 writes=0 power=denied\nV19_VM_PREFLIGHT$mode errno=13" expected.txt
if [[ "$mode" == 341 ]]; then
    sed -i '/^V19_VM_PREFLIGHT341/c MIEL19 V341 isolated=2 conflict=2 rollback=ok released=2\nMIEL19 V341 iomem conn=unavailable wifi=unavailable power=untouched\nV19_VM_PREFLIGHT341 errno=16' expected.txt
fi
if [[ "$mode" == 342 || "$mode" == 343 ]]; then
    sed -i "/^V19_VM_PREFLIGHT$mode/i MIEL19 V342 pools=2 nested=blocked worker=blocked retry=ok iomem=untouched power=denied" expected.txt
fi
if [[ "$mode" == 343 ]]; then
    sed -i '/^MIEL19 V342/i MIEL19 V343 absent=1 unknown=8 denied=8 lost=8 busy=1 epoch=1 emi=1 power=denied' expected.txt
    sed -i '/^for rail in/i nodes["/gps@18c00000"] = "status pinctrl-names"' fixture339.py
fi
