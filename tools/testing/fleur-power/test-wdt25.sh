#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# QEMU virt, 1 МиБ вне ОЗУ Linux. Слова MODE и LENGTH не имитируют ход таймера.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
k=$(realpath -e "$1")
bb=$(realpath -e "$2")
out=$(realpath -m "$3")
profile=${4:-fixed}
q=${QEMU:-qemu-system-aarch64}
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
[[ $profile == control || $profile == fixed ]]
grep -qx CONFIG_MEDIATEK_WATCHDOG=y "$k/.config"
mkdir "$out"
cd "$out"
mkdir -p root/{bin,dev,proc,sys}
cp "$lab"/test-{wdt,pm}25.c .
echo 'obj-m := test-wdt25.o test-pm25.o' > Makefile
make -s -C "$k" M="$out" W=1 KCFLAGS=-Werror modules
cp test-{wdt,pm}25.ko root/
install -m755 "$bb" root/bin/busybox
install -m755 "$lab/init-wdt25.sh" root/init
(cd root;find . -print0 | cpio -0 -o --quiet -H newc | gzip -n > ../init.gz)
args=(-cpu cortex-a76 -smp 8 -m 1024 -nic none -nographic -monitor none -no-reboot)
"$q" -machine virt,dumpdtb=virt.dtb "${args[@]}"
dtc="$k/scripts/dtc/dtc"
"$dtc" -q -I dtb -O dts -o virt.dts virt.dtb
cases=(inherited)
if [[ $profile == fixed ]]; then cases+=(off generic nowayout); fi
for c in "${cases[@]}"; do
    mode=0x5d
    prop='xiaomi,miel-v21-conn-reset;'
    param=
    case $c in
        off) mode=0x5c;;
        generic) prop=;;
        nowayout) param=mtk_wdt.nowayout=1;;
    esac
    cat virt.dts - >"$c.dts" <<DTS
/ {
    fleur,wdt25-test;
    toprgu@7ff00000 {
        compatible = "mediatek,mt6785-wdt";
        reg = <0 0x7ff00000 0 0x1000>;
        #reset-cells = <1>;
        $prop
    };
};
DTS
    "$dtc" -q -I dts -O dtb -o "$c.dtb" "$c.dts"
    log="$c.log"
    timeout 90 "$q" -machine virt "${args[@]}" -dtb "$c.dtb" \
        -device loader,addr=0x7ff00000,data="$mode",data-len=4 \
        -device loader,addr=0x7ff00004,data=0xf000,data-len=4 \
        -kernel "$k/arch/arm64/boot/Image" -initrd init.gz \
        -append "console=ttyAMA0 rdinit=/init panic=-1 mem=1023M suspend.pm_test_delay=1 mtk_wdt.timeout=30 $param wdt_case=$c" \
        >"$log" 2>&1 || { tail -20 "$log";exit 1; }
    grep -q '^WDT25_OK' "$log" || { tail -25 "$log";exit 1; }
    if grep -Eq 'BUG:|WARNING: CPU|Kernel panic|Call trace:|Unknown symbol|Oops:|WDT25_FAIL' "$log";then exit 1;fi
    python3 -IB - "$log" "$profile" "$c" "$(cat "$k/include/config/kernel.release")" <<'PY'
from pathlib import Path
import re
import sys

file, profile, case, release = sys.argv[1:]
text = Path(file).read_text()
probe = re.findall(r"WDT25 hw=(\d) active=(\d) nowayout=(\d) pause_worker=(\d) timeout=(\d+) pretimeout=(\d+)", text)
if case == "generic":
    assert not probe
else:
    assert len(probe) == 1, probe
    hw, active, locked, paused, timeout, pre = map(int, probe[0])
    assert (hw, active, locked, timeout, pre) == (int(case != "off"), 0, int(case == "nowayout"), 30, 0), probe
    assert paused == int(case == "inherited" and profile == "fixed"), probe
if case == "inherited":
    reloads = re.findall(r"WDT25_RELOAD (\d+)", text)
    assert len(reloads) == 1 and 0 < int(reloads[0]) < 23, reloads
    print("WDT25_WORKER", profile, reloads[0])
samples = re.findall(r"WDT25 (\w+) mode=(\w+) length=(\w+)", text)
assert samples and samples[0][0] == "initial", samples
mode = 0x5c if case == "off" else 0x5d
sleep_mode = mode & ~1 if case == "inherited" and profile == "fixed" else mode
# При отсутствии свойства Miel штатный 7.4 без IRQ отключает DUAL
# и IRQ_EN и останавливает запущенный загрузчиком таймер на время сна.
if case == "generic" and release == "7.4.0-fleur":
    mode, sleep_mode = 0x15, 0x14
for stage, m, length in samples:
    expected = mode if stage in ("initial", "complete") else sleep_mode
    assert int(m, 16) & 0xffffff == expected, (stage, m, expected)
    assert length == samples[0][2], (stage, length)
returns = re.findall(r"WDT25_RETURN (-?\d+)", text)
if case == "nowayout":
    assert returns == ["-16"] and not any(s in ("late", "syscore") for s, _, _ in samples)
else:
    assert returns == ["0", "-5", "0"], returns
    assert [s for s, _, _ in samples] == ["initial", "late", "syscore", "complete", "late", "complete", "late", "syscore", "complete"], samples
print("WDT25_PASS", profile, case, "probe", probe, "modes", [m[-2:] for _, m, _ in samples], "rc", returns)
PY
done
