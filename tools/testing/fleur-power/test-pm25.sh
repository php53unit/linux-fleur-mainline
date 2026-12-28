#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Отдельная машина без сети, дисков и USB. Модуль остаётся только в initramfs QEMU.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
k=$(realpath -e "$1")
bb=$(realpath -e "$2")
out=$(realpath -m "$3")
q=${QEMU:-qemu-system-aarch64}
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
for c in PM_DEBUG PM_SLEEP_DEBUG SUSPEND HOTPLUG_CPU PM_GENERIC_DOMAINS_SLEEP PSTORE_RAM; do
    grep -qx "CONFIG_$c=y" "$k/.config"
done
grep -qx '# CONFIG_PM_TEST_SUSPEND is not set' "$k/.config"
grep -qx '# CONFIG_PSTORE_CONSOLE is not set' "$k/.config"
mkdir "$out"
cd "$out"
mkdir -p root/{bin,sys,proc,dev}
cp "$lab/test-pm25.c" "$lab/test-rr25.c" "$lab/../../../drivers/soc/mediatek/miel-rr.h" .
echo 'obj-m := test-pm25.o test-rr25.o' > Makefile
make -s -C "$k" M="$out" W=1 KCFLAGS=-Werror modules
cp test-pm25.ko test-rr25.ko root/
install -m755 "$bb" root/bin/busybox
install -m755 "$lab/init-pm25.sh" root/init
(cd root;find . -print0 | cpio -0 -o --quiet -H newc | gzip -n > ../init.gz)
# Проверяем, что при добавлении платформы Linux учитывает явный выбор s2idle.
args='console=ttyAMA0 rdinit=/init panic=-1 cpuidle.off=0 suspend.pm_test_delay=1'
for profile in control auto s2idle; do
    hold=1
    if [[ $profile == control ]]; then hold=0; fi
    opt=
    target='s2idle [deep]'
    if [[ $profile == s2idle ]]; then
        opt=mem_sleep_default=s2idle
        target='[s2idle] deep'
    fi
    restart=(-no-reboot)
    if [[ $profile == auto ]]; then
        # Вне доступной гостю ОЗУ оставляем 1 МиБ для проверки ramoops.
        restart=()
        opt='pm25_store=1 mem=1023M ramoops.mem_address=0x7ff00000 ramoops.mem_size=0xe0000'
        opt+=' ramoops.pmsg_size=0x10000 ramoops.console_size=0x40000'
    fi
    log="$profile.log"
    timeout 180 "$q" -machine virt -cpu cortex-a76 -smp 8 -m 1024 \
        -nic none -nographic -monitor none "${restart[@]}" \
        -kernel "$k/arch/arm64/boot/Image" -initrd init.gz \
        -append "$args pm25_hold_dis=$hold $opt" > "$log" 2>&1 || { tail -20 "$log"; exit 1; }
    grep -E 'PM25_(BEGIN|DEFAULT|OK|FAIL)' "$log"
    if grep -Eq 'BUG:|WARNING: CPU|Kernel panic|Call trace:|PM25_FAIL|Unknown symbol|Oops:' "$log"; then
        exit 1
    fi
    grep -Fq "PM25_DEFAULT $target" "$log"
    grep -q 'PM25_OK cpu=0-7 ok=9 expected_errors=3 entered=0' "$log"
    # Счётчик success растёт и в pm_test. Отдельно сверяем выполненные вызовы.
    python3 -IB - "$log" "$hold" <<'PY'
from pathlib import Path
import re
import sys

log = Path(sys.argv[1]).read_text()
runs = re.findall(r"PM25_BEGIN (\w+) (\w+) (-?\d+)\n(.*?)PM25_END \1 \2 \3\n", log, re.S)
assert len(runs) == 12, len(runs)
for mode, stage, rc, body in runs:
    sleep = "s2idle" if mode == "native" else "deep"
    assert f"PM: suspend entry ({sleep})" in body, (mode, stage)
    if rc == "0":
        assert "suspend debug: Waiting for" in body, (mode, stage)
    if mode == "native":
        continue
    # Для сравнения выключаем защиту только в контрольном госте.
    would_power_off = stage in ("platform", "processors", "core") and rc == "0"
    timeouts = int(sys.argv[2] == "0" and would_power_off)
    assert body.count("PM25_DIS_TIMEOUT") == timeouts, (stage, timeouts)
    expected = []
    if stage != "freezer":
        expected = ["suspend", "resume"]
    if stage in ("platform", "processors", "core"):
        expected[1:1] = ["late"] if rc == "-5" else ["late", "noirq", "resume_noirq", "early"]
    if stage in ("processors", "core"):
        for i in range(1, 8):
            assert f"CPU{i} killed" in body and f"CPU{i} is up" in body, (stage, i)
    if stage == "core":
        expected[3:3] = ["syscore_suspend", "syscore_resume"]
    seen = re.findall(r"PM25_DEVICE (\w+)", body)
    assert seen == expected, (stage, rc, seen, expected)
print("PM25_DIS_CHECK", sys.argv[1], "timeouts", log.count("PM25_DIS_TIMEOUT"))
if sys.argv[1] == "auto.log":
    restored = re.findall(r"^PM25_RECOVER_BEGIN\n(.*?)^PM25_RECOVER_END", log, re.M | re.S)
    assert len(restored) == 1, "no saved markers"
    expected = []
    def mark(stage, cpu=-1, rc=0):
        expected.append(f"PM25 {stage} {cpu} {rc}")

    for mode, stage, rc, _ in runs:
        if mode != "model" or stage in ("freezer", "devices"):
            continue
        mark(stage)
        mark("devices")
        mark("late", rc=rc)
        if rc == "0":
            mark("noirq")
            if stage in ("processors", "core"):
                mark("disable")
                for cpu in range(7, 0, -1):
                    mark("down", cpu)
                    mark("down_done", cpu)
                mark("disabled")
                if stage == "core":
                    for name in ("syscore", "syscore_done", "syscore_resume", "syscore_resumed"):
                        mark(name)
                mark("enable")
                for cpu in range(1, 8):
                    mark("up", cpu)
                    mark("up_done", cpu)
                mark("enabled")
            mark("resume_noirq")
            mark("resume_early")
        mark("resumed", rc=rc)
        mark("end", rc=rc)
    actual = restored[0].splitlines()
    assert actual == expected, (len(actual), len(expected), actual[:8])
    assert log.count("miel-rr-test: layout, torn, stages and bounds OK") == 1
    assert log.count("miel-rr-test: recovered psci_call") == 1
    print("PM25_RECOVER_OK", len(actual), "SRAM psci_call")
else:
    assert "pm_test markers ready" not in log
print("PM25_CALLBACKS_OK")
PY
done
