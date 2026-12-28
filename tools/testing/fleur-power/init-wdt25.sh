#!/bin/busybox sh
# SPDX-License-Identifier: GPL-2.0-only
b=/bin/busybox
fail() { echo "WDT25_FAIL $1"; $b poweroff -f; exit 1; }
test "$$" = 1 || exit 1
$b mount -t devtmpfs devtmpfs /dev || fail dev
$b mount -t proc proc /proc || fail proc
$b mount -t sysfs sysfs /sys || fail sys
$b grep -aq linux,dummy-virt /proc/device-tree/compatible || fail board
test -e /proc/device-tree/fleur,wdt25-test || fail guest
cd /sys/power || fail power
test -e /dev/watchdog0 || fail watchdog
if test "$wdt_case" = generic; then
    if $b insmod /test-wdt25.ko; then fail wrong_device; fi
else
    $b insmod /test-wdt25.ko || fail probe
    $b rmmod test_wdt25 || fail unload
fi
$b insmod /test-pm25.ko || fail pm
p=/sys/module/test_pm25/parameters
echo deep >mem_sleep || fail deep
echo core >pm_test || fail select
run() {
    $b grep -Fq '[core]' pm_test || fail guard
    rc=0
    echo mem >state || rc=$($b cat suspend_stats/last_failed_errno)
    test "$rc" = "$1" || fail "errno=$rc"
    test "$($b cat "$p/entered")" = 0 || fail enter
    test "$($b cat /sys/devices/system/cpu/online)" = 0-7 || fail cpus
    echo "WDT25_RETURN $rc"
}
if test "$wdt_case" = nowayout; then
    run -16
else
    run 0
    echo 1 >"$p/fail_late" || fail late
    run -5
    echo 0 >"$p/fail_late" || fail clear
    run 0
fi
echo none >pm_test || fail restore
if test "$wdt_case" = inherited; then
    # Только RAM virt. Ждём новую запись потока после завершения resume.
    $b devmem 0x7ff00008 32 0 || fail clear_reload
    elapsed=0
    while test "$elapsed" -lt 23; do
        value=$($b devmem 0x7ff00008 32) || fail read_reload
        if test "$((value))" = "$((0x1971))"; then break; fi
        $b sleep 1 || fail wait
        elapsed=$((elapsed + 1))
    done
    test "$elapsed" -lt 23 || fail worker
    echo "WDT25_RELOAD $elapsed"
fi
echo WDT25_OK
$b poweroff -f
