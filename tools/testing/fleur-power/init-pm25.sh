#!/bin/busybox sh
# SPDX-License-Identifier: GPL-2.0-only
# Только initramfs QEMU. Никакой загрузки с телефона или физических дисков.
b=/bin/busybox
fail() { echo "PM25_FAIL $1"; $b poweroff -f; exit 1; }
test "$$" = 1 || exit 1
$b mount -t devtmpfs devtmpfs /dev || fail dev
$b mount -t proc proc /proc || fail proc
$b mount -t sysfs sysfs /sys || fail sys
$b mount -t debugfs debugfs /sys/kernel/debug || fail debug
$b grep -aq 'linux,dummy-virt' /proc/device-tree/compatible || fail board
if test "$pm25_store" = 1; then
    $b mount -t pstore pstore /sys/fs/pstore || fail pstore
    log=/sys/fs/pstore/console-ramoops-0
    if test -s "$log"; then
        $b insmod /test-rr25.ko recover=1 || fail rr_recover
        echo PM25_RECOVER_BEGIN
        $b cat "$log" || fail read
        echo PM25_RECOVER_END
        $b poweroff -f
        exit 0
    fi
    $b dmesg | $b grep -q 'Miel: pm_test markers ready' || fail markers
    $b insmod /test-rr25.ko || fail rr_seed
fi
cd /sys/power || fail sysfs
stats=suspend_stats
params=/sys/module/test_pm25/parameters
cpus=/sys/devices/system/cpu/online
check() { test "$($b cat "$1")" = "$2" || fail "$1"; }
check "$cpus" 0-7
check mem_sleep '[s2idle]'
$b cat /sys/kernel/debug/psci || fail psci
$b grep -q 'SYSTEM_SUSPEND is supported' /sys/kernel/debug/psci && fail firmware
test -w pm_test || fail pm_test
echo 1 >pm_debug_messages || fail debug_pm
echo 1 >pm_print_times || fail times
if echo invalid >pm_test 2>/dev/null;then fail invalid;fi
$b grep -Fq '[none]' pm_test || fail default
run() {
    step=$1
    expected=$2
    echo "PM25_BEGIN $mode $step $expected"
    before=$($b cat "$stats/success")
    errors=$($b cat "$stats/fail")
    echo "$step" >pm_test || fail select
    $b grep -Fq "[$step]" pm_test || fail readback
    if echo mem >state;then
        test "$expected" = 0 || fail unexpected_success
        check "$stats/success" "$((before+1))"
        check "$stats/fail" "$errors"
    else
        test "$expected" != 0 || fail unexpected_error
        check "$stats/last_failed_errno" "$expected"
        check "$stats/fail" "$((errors+1))"
        check "$stats/success" "$before"
    fi
    echo none >pm_test || fail reset
    $b grep -Fq '[none]' pm_test || fail reset_readback
    check "$cpus" 0-7
    if test "$mode" = model;then check "$params/entered" 0;fi
    echo "PM25_END $mode $step $expected"
}
mode=native
for s in freezer devices platform;do run "$s" 0;done
# Ядро обязано отвергнуть эти уровни для s2idle до заморозки процессов.
for s in processors core;do run "$s" -11;done
case "$pm25_hold_dis" in
    1) held=Y;;
    0) held=N;;
    *) fail hold_dis;;
esac
$b insmod /test-pm25.ko hold_dis="$pm25_hold_dis" || fail model
check "$params/hold_dis" "$held"
test -d /sys/kernel/debug/pm_genpd/fleur-pm25-dis || fail domain
echo "PM25_DEFAULT $($b cat mem_sleep)"
echo deep >mem_sleep || fail deep
$b grep -Fq '[deep]' mem_sleep || fail deep_readback
mode=model
for s in freezer devices platform processors core;do run "$s" 0;done
echo 1 >"$params/fail_late" || fail inject
run platform -5
check "$stats/last_failed_dev" fleur-pm25
check "$stats/last_failed_step" suspend_late
echo 0 >"$params/fail_late" || fail clear
run core 0
check "$stats/success" 9
check "$stats/fail" 3
check "$stats/failed_suspend_late" 1
echo s2idle >mem_sleep || fail restore
$b grep -Fq '[s2idle]' mem_sleep || fail restored_mode
echo PM25_OK cpu=0-7 ok=9 expected_errors=3 entered=0
if test "$pm25_store" = 1; then
    $b reboot -f || fail reboot
    exit 0
fi
$b poweroff -f
