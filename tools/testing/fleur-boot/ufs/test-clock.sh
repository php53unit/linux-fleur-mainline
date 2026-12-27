#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Точное ядро и initramfs из диагностики. Только память QEMU, без дисков.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
image=$(realpath "$1")
mkdir "$2"
cd "$2"
python3 -B - "$lab" "$image" <<'PY'
import gzip
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from build import boot, contents
kernel, ram, _ = boot.unpack(Path(sys.argv[2]).read_bytes())
if "root-map" in contents(ram):
    raise ValueError("нужна диагностика")
Path("Image").write_bytes(gzip.decompress(kernel))
Path("initramfs.gz").write_bytes(ram)
PY

qemu=("${QEMU:-qemu-system-aarch64}" -cpu cortex-a76 -m 768 -nographic -nic none -no-reboot)
"${qemu[@]}" -machine virt,dumpdtb=virt.dtb
# Подложка для проверки чтения CG2 и CG3 — страница памяти в виртуальной машине.
# Нет физических адресов MT6781 или реального контроллера UFS.
cat >fixture.dts <<'EOF'
/dts-v1/;
/plugin/;
/ {
    fragment@0 {
        target-path = "/";
        __overlay__ {
            compatible = "linux,dummy-virt", "xiaomi,miel", "mediatek,mt6781";
            #address-cells = <2>;
            #size-cells = <2>;
            reserved-memory {
                #address-cells = <2>;
                #size-cells = <2>;
                ranges;
                test@60000000 {
                    reg = <0 0x60000000 0 0x1000>;
                    no-map;
                };
            };
            infracfg_ao@60000000 {
                compatible = "syscon", "simple-mfd";
                reg = <0 0x60000000 0 0x1000>;
                ufs-clocks {
                    compatible = "xiaomi,miel-ufs-clocks";
                    #clock-cells = <1>;
                };
            };
        };
    };
};
EOF
dtc -@ -I dts -O dtb -o fixture.dtbo fixture.dts
fdtoverlay -i virt.dtb -o probe.dtb fixture.dtbo

# На плате PID 1 оставляет STOP на консоли. Завершаем лишь процесс QEMU.
run_check() {
    local name=$1 slot=$2 expected=$3
    shift 3
    local pid
    "${qemu[@]}" -machine virt -kernel Image -initrd initramfs.gz "$@" \
        -append "console=ttyAMA0 rdinit=/init panic=-1 androidboot.slot_suffix=_$slot" \
        </dev/null >"$name.log" 2>&1 &
    pid=$!
    for _ in {1..450}; do
        kill -0 "$pid" 2>/dev/null || break
        grep -qa "MIEL-UFS STOP $expected" "$name.log" && break
        sleep 0.1
    done
    kill "$pid" 2>/dev/null || true
    wait "$pid" || true
    if ! grep -qa "MIEL-UFS STOP $expected" "$name.log" ||
        grep -qaE 'Kernel panic|MIEL-UFS SWITCH|Unknown symbol|invalid module format|WARNING: CPU:' "$name.log"; then
        tail -25 "$name.log"
        exit 1
    fi
}
run_check wrong-slot b slot -dtb probe.dtb
run_check wrong-board a platform
run_check cg2 a platform -dtb probe.dtb -device loader,addr=0x600000ac,data=0x40000000,data-len=4
grep -qa 'miel-ufs: gated cg2=0x40000000' cg2.log
run_check axi a platform -dtb probe.dtb -device loader,addr=0x600000c8,data=0x20,data-len=4
grep -qa 'miel-ufs: gated cg2=0x0 axi=0x20' axi.log
run_check gates-open a rejected -dtb probe.dtb
grep -qa 'MIEL-UFS REJECT timeout' gates-open.log
echo 'MIEL_UFS_CLOCK_QEMU_OK 5'
