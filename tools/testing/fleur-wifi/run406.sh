#!/bin/bash
# Проверка жизненного цикла probe на QEMU virt.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
image=$(realpath -e "$1")
dt=$(realpath -e "$2")
out=$(realpath -e "$3")
[[ -d "$out" && -z $(ls -A "$out") ]]
emi_module=
if [[ $# -ge 4 ]]; then emi_module=$(realpath -e "$4"); fi
stage=
if [[ $# -ge 6 ]]; then stage=$(realpath -e "$5"); pmic=$(realpath -e "$6"); fi
cd "$out"
loader=()
if [[ ${7:-negative} == axiread ]]; then
    loader=(-device loader,addr=0x2401bc018,data=0x12345678,data-len=4
            -device loader,addr=0x2401bc020,data=0xa5a50003,data-len=4
            -device loader,addr=0x240104208,data=0x00100005,data-len=4)
fi
if [[ ${7:-negative} == mmio || ${7:-negative} == live || ${7:-negative} == report || ${7:-negative} == axiread ]]; then
    cp "$dt" axi.dtb
    fdtput -tx axi.dtb /wifi@18000000 reg 2 40100000 0 100000
    dt="$out/axi.dtb"
fi
PYTHONPATH="$lab" python3 -B - "$image" "${7:-negative}" <<'PY'
import gzip
from hashlib import sha256
from pathlib import Path
import sys
from boot352 import entries, unpack
from ready352 import PINS

blob = Path(sys.argv[1]).read_bytes()
report = sys.argv[2] == "report"
if sha256(blob).hexdigest() != PINS[406 if report else 405]:
    raise SystemExit("image hash")
kernel, ram, _ = unpack(blob)
if report:
    files, _ = entries(gzip.decompress(ram))
    Path("report345").write_bytes(files["report345"][1])
Path("Image").write_bytes(gzip.decompress(kernel))
PY
cp "$lab"/{test406.c,probe406.h,lease406.h,lease342.h,owner406.h,handoff406.h,gen4m-live406.h,dma406.h,rom-live406.h,axi-drain406.h,live-owner406.h,axi-snapshot406.h,stop-dma406.h} .
cp "$WMT406/miel-wmt-memory.h" .
mkdir wmt pwrap
cp "$WMT406"/{miel-wmt-memory.c,miel-wmt-memory.h,Makefile} wmt/
cp "$WMT406"/../pwrap/*.h pwrap/
cp "$lab"/{provider406.h,lease342.h,owner406.h} wmt/
sed -i 's/"provider342.h"/"provider406.h"/' wmt/miel-wmt-memory.c
make -s -C "$KDIR" M="$out/wmt" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
echo 'obj-m := test406.o' >Makefile
make -s -C "$KDIR" M="$out" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$out/wmt/Module.symvers" modules
cat >init <<'SH'
#!/bin/sh
if test -f /report345; then
    /bin/busybox --install -s /bin
    /bin/busybox mount -t proc proc /proc
    /bin/busybox mount -t sysfs sysfs /sys
    if /report345; then /bin/busybox cat /run/frame345; fi
fi
if /bin/busybox insmod /miel-wmt-memory.ko; then
    tested=0
    if test -f /miel-emi.ko; then
        /bin/busybox insmod /miel-emi.ko || exec /bin/busybox poweroff -f
        echo V406_EMI_MODULE_OK
        if test -d /run/miel-v19; then
            test -d /sys/class || /bin/busybox mount -t sysfs sysfs /sys || exec /bin/busybox poweroff -f
            /bin/busybox insmod /vm-pmic.ko || exec /bin/busybox poweroff -f
            cd /run/miel-v19
            if test -f /axi-mode; then mode=$(/bin/busybox cat /axi-mode); else mode=negative; fi
            for mod in miel-diag wmt_build_in_adapter btif wmt_drv wmt_chrdev_wifi; do
                /bin/busybox insmod "./$mod.ko" || exec /bin/busybox poweroff -f
            done
            if /bin/busybox insmod ./wlan_drv_gen4m.ko; then
                test -n "$(/bin/busybox ls /sys/class/ieee80211)" || exec /bin/busybox poweroff -f
                if test "$mode" = mmio || test "$mode" = live || test "$mode" = report || test "$mode" = axiread; then
                    test -L /sys/bus/platform/devices/CONNAC/driver || exec /bin/busybox poweroff -f
                    echo V406_AXI_BOUND
                elif test "$mode" = fixed; then
                    test ! -L /sys/bus/platform/devices/CONNAC/driver || exec /bin/busybox poweroff -f
                    echo V406_AXI_UNBOUND
                fi
                echo V406_GEN4M_PHY_OK
                if test "$mode" = live || test "$mode" = axiread; then
                    /bin/busybox insmod /test406.ko live_guard=1 "axi_fixture=$([ "$mode" = axiread ] && echo 1 || echo 0)" || exec /bin/busybox poweroff -f
                    tested=1
                    echo V406_GUEST_OK
                fi
                /bin/busybox rmmod wlan_drv_gen4m || exec /bin/busybox poweroff -f
            else
                echo V406_GEN4M_REJECTED
            fi
            test ! -e /sys/class/net/wlan0 || exec /bin/busybox poweroff -f
        fi
    fi
    if test "$tested" = 0 && /bin/busybox insmod /test406.ko; then echo V406_GUEST_OK; fi
fi
/bin/busybox poweroff -f
SH
cat >guest.list <<LIST
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
dir /bin 0755 0 0
file /bin/busybox $BUSYBOX 0755 0 0
slink /bin/sh busybox 0777 0 0
file /init $out/init 0700 0 0
file /miel-wmt-memory.ko $out/wmt/miel-wmt-memory.ko 0600 0 0
file /test406.ko $out/test406.ko 0600 0 0
LIST
if [[ ${7:-negative} == report ]]; then
    printf 'dir /proc 0755 0 0\ndir /sys 0755 0 0\ndir /run 0755 0 0\nfile /report345 %s/report345 0700 0 0\n' "$out" >>guest.list
fi
if [[ -n $emi_module ]]; then
    printf 'file /miel-emi.ko %s 0600 0 0\n' "$emi_module" >>guest.list
fi
if [[ -n $stage ]]; then
    printf 'dir /sys 0755 0 0\ndir /run 0755 0 0\ndir /run/miel-v19 0755 0 0\nfile /vm-pmic.ko %s 0600 0 0\n' "$pmic" >>guest.list
    printf "%s\n" "${7:-negative}" >axi-mode
    printf "file /axi-mode %s/axi-mode 0600 0 0\n" "$out" >>guest.list
    for file in "$stage"/*; do
        name=${file##*/}
        [[ $name != miel-emi.ko ]] || continue
        printf 'file /run/miel-v19/%s %s 0600 0 0\n' "$name" "$file" >>guest.list
    done
fi
"$KDIR/usr/gen_init_cpio" -t 1797379200 guest.list | gzip -n >guest.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    "${loader[@]}" -kernel Image -machine virt,gic-version=3 -dtb "$dt" -initrd guest.gz \
    -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/init androidboot.slot_suffix=_b' >guest.log 2>&1
grep 'V406_ROM_GATE stale=blocked provider=required' guest.log
grep 'V406_WFDMA_STOP idle=ok timeout=blocked readback=checked' guest.log
grep 'V406_AXI_DEBUG axidbg=00001234:00000080/00000000:00000000' guest.log
grep 'V406_AXI_DRAIN ack_only=blocked fresh_and_drained=accepted' guest.log
grep 'V406_DMA stopped=verified busy=blocked drain=required' guest.log
grep 'V406_HANDOFF passed=4' guest.log
grep 'V406_PROBE passed=5 provider_blocked=1' guest.log
grep V406_GUEST_OK guest.log
if [[ -n $emi_module ]]; then grep V406_EMI_MODULE_OK guest.log; fi
grep -q 'reboot: Power down' guest.log
if grep -E 'Unknown symbol|Kernel panic|BUG:|WARNING: CPU|Oops:' guest.log; then exit 1; fi

if [[ -n $stage ]]; then
    if [[ ${7:-negative} != negative ]]; then
        grep 'V406_VIRT_EMI groups=4 model_lock18=1' guest.log
        grep 'V406_GEN4M_PHY_OK' guest.log
        grep "V406_AXI_EMI18 verified=2 writes=0" guest.log
        if [[ ${7:-negative} == virt || ${7:-negative} == fixed ]]; then
            grep "WIFI-OF: of_address_to_resource fail" guest.log
            if [[ ${7:-negative} == fixed ]]; then
                grep "V269 AXI missing CSR ret=-19" guest.log
                grep V406_AXI_UNBOUND guest.log
            fi
        else
            grep "mtk_axi_probe() done" guest.log
            grep V406_AXI_BOUND guest.log
            grep "wmt wlan cb register" guest.log
            if grep -q "WIFI-OF: of_address_to_resource fail" guest.log; then exit 1; fi
        fi
    else
        grep 'MIEL19 Gen4m WMT_EMI27=-13 before_wiphy=1' guest.log
        grep -q V406_GEN4M_REJECTED guest.log
    fi
fi
if [[ ${7:-negative} == live ]]; then
    grep V406_GEN4M_LIVE guest.log
    grep 'V406_OWNER lock=required drain=required epoch=checked' guest.log
fi

if [[ ${7:-negative} == report ]]; then
    python3 -B "$lab/verify-report406.py" guest.log
fi

if [[ ${7:-negative} == axiread ]]; then
    grep V406_AXI_MMIO_READ guest.log
    grep V406_AXI_STOP_MMIO guest.log
fi
