#!/bin/busybox sh
# SPDX-License-Identifier: GPL-2.0-only
# Только для QEMU, без Wi-Fi и реальных устройств.
b=/bin/busybox
fail() { echo "WLAN25_FAIL $1"; $b poweroff -f; exit 1; }
test "$$" = 1 || exit 1
$b mount -t devtmpfs devtmpfs /dev || fail dev
$b mount -t proc proc /proc || fail proc
$b mount -t sysfs sysfs /sys || fail sys
$b grep -aq 'linux,dummy-virt' /proc/device-tree/compatible || fail board
$b mount -t debugfs debugfs /sys/kernel/debug || fail debug
$b grep -q 'SYSTEM_SUSPEND is supported' /sys/kernel/debug/psci && fail firmware
$b insmod /test-pm25.ko hold_dis=1 || fail model
cd /sys/power || fail sysfs
echo deep >mem_sleep || fail deep
p=/sys/module/test_wlan25/parameters
m=/sys/module/test_pm25/parameters
check() { test "$($b cat "$1")" = "$2" || fail "$1"; }
reject() {
    if $b insmod "$@";then fail unexpected_load;fi
    test ! -d "$p" || fail leak
}
reject /test-wlan25.ko
echo processors >pm_test || fail select
reject /board/test-wlan25.ko
reject /test-wlan25.ko wrong_name=1
reject /test-wlan25.ko extra_wake=1
reject /test-wlan25.ko deep_pid=2
$b insmod /test-wlan25.ko fail_second=1 || fail partial
if echo mem >state;then fail second_not_rejected;fi
check "$p/consumed" Y
check "$p/changed" N
check "$p/restored" Y
$b rmmod test_wlan25 || fail partial_unload
echo WLAN25_REJECTIONS_OK
$b insmod /test-wlan25.ko || fail insmod
echo platform >pm_test || fail change
if echo mem >state;then fail wrong_stage;fi
check "$p/changed" N
check "$p/consumed" N
$b rmmod test_wlan25 || fail unload
for mode in processors error core;do
    test "$mode" = error && stage=processors || stage=$mode
    echo "$stage" >pm_test || fail stage
    $b grep -Fq "[$stage]" pm_test || fail readback
    $b insmod /test-wlan25.ko || fail activate
    if test "$mode" = error;then
        echo 1 >"$m/fail_late" || fail inject
        if echo mem >state;then fail unexpected_success;fi
        check suspend_stats/last_failed_errno -5
        echo 0 >"$m/fail_late" || fail clear
    else
        echo mem >state || fail run
    fi
    check "$p/consumed" Y
    check "$p/changed" N
    check "$p/restored" Y
    check /sys/devices/system/cpu/online 0-7
    check "$m/entered" 0
    if echo mem >state;then fail reused;fi
    check "$p/changed" N
    $b rmmod test_wlan25 || fail unload
    test ! -d "$p" || fail leak
    echo "WLAN25_RESTORED $mode"
done
echo none >pm_test || fail reset
# На virt установлен тестовый enter, который всегда отказывает без SMC.
echo 1 >pm_debug_messages || fail debug_on
$b sh -ec '
    /bin/busybox insmod /test-wlan25.ko deep_pid=$$
    if /bin/busybox sh -c "echo mem >state";then exit 1;fi
    test "$(/bin/busybox cat /sys/module/test_wlan25/parameters/consumed)" = N
    if echo mem >state;then exit 1;fi
' || fail owner
check "$p/consumed" Y
check "$p/changed" N
check "$p/restored" Y
check "$m/entered" 1
check /sys/devices/system/cpu/online 0-7
$b rmmod test_wlan25 || fail deep_unload
$b dmesg | $b grep 'PM25 platform ' | $b sed 's/^/RING /'
echo WLAN25_ENTER_REJECT_OK
echo WLAN25_OK
$b poweroff -f
