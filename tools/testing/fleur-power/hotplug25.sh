#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Разовая проверка штатного hotplug без перехода в сон.
set -eu
umask 077
export LC_ALL=C
cpu=/sys/devices/system/cpu
case ${1-} in
    virt)
        grep -aq 'linux,dummy-virt' /proc/device-tree/compatible
        board=virt
        log=/tmp/pm25-"$2".log
        ;;
    miel)
        grep -aq 'xiaomi,miel' /proc/device-tree/compatible
        grep -qw 'androidboot.slot_suffix=_a' /proc/cmdline
        test "$(findmnt -n -o SOURCE /)" = /dev/sdc59
        test "$(uname -v |cut -d' ' -f1)" = '#14'
        journalctl -k -b --no-pager -o cat | grep -Fxq 'miel-cpuhp: MT6781 CPU0-5 / CPU6-7 ready'
        test "$(cat /proc/sys/kernel/random/boot_id)" = "$3"
        for t in sleep suspend;do
            case $(systemctl is-enabled "$t.target" || :) in masked|masked-runtime) ;; *) exit 2;; esac
        done
        test ! -e /sys/module/test_wlan25
        test ! -e /run/fleur-idle24
        test "$2" = single || test "$2" = pair
        board=miel
        d=/var/log/fleur-hotplug25-"$3"
        if test "$2" = single;then
            mkdir -m700 "$d"
        else
            test -d "$d" && test ! -L "$d"
            grep -qx 'PASS single' "$d/single.log"
        fi
        log=$d/$2.log
        ;;
    *) exit 2;;
esac
case "$2" in single|pair|abort) ;; *) exit 2;; esac
set -C
: >"$log"
set +C
note() {
    echo "$*" >>"$log"
    if test "$1" = BEFORE || test "$1" = PASS;then
        case "$log" in /var/log/*) sync -f "$log";; *) sync;; esac
    fi
    echo "$*"
}
check() {
    test "$(cat "$cpu/online")" = 0-7
    grep -Fq '[none]' /sys/power/pm_test
    test "$(cat /sys/power/suspend_stats/success)" = 0
    test "$(cat /sys/power/suspend_stats/fail)" = 0
    if test "$1" = virt;then return 0;fi
    test "$(cat /sys/fs/ext4/sdc59/errors_count)" = 0
    test "$(cat /sys/class/power_supply/miel_battery/capacity)" -gt 30
    temp=$(cat /sys/class/power_supply/miel_battery/temp)
    test "$temp" -gt 50 && test "$temp" -lt 380 || exit 3
    test "$(cat /sys/module/miel_freq/parameters/thermal_limited)" = N
    awk '$5!=0 || $2 < 1 {bad=1} END {exit (bad || NR!=2)}' /sys/module/miel_lvts/parameters/counters
    n=0
    for z in /sys/class/thermal/thermal_zone*;do
        case $(cat "$z/type") in
            miel_a55|miel_a76)
                temp=$(cat "$z/temp")
                test "$temp" -gt 5000 && test "$temp" -lt 50000 || exit 3
                note TEMP "$(cat "$z/type")" "$temp"
                n=$((n+1));;
        esac
    done
    test "$n" = 2
    for c in 0 1 2 3 4 5 6 7;do
        test "$(cat "$cpu/cpu$c/cpuidle/state1/disable")" = 1
    done
    test "$(cat "$cpu/cpu6/topology/cluster_cpus_list")" = 6-7
    test "$(cat "$cpu/cpu6/cpufreq/scaling_driver")" = miel-div
    test "$(cat "$cpu/cpu6/cpufreq/affected_cpus")" = "6 7"
}
transition() {
    node=$cpu/cpu$1/online
    test "$(cat "$node")" != "$2"
    note BEFORE "$1" "$2"
    if test "$board" = miel && test "$2" = 0;then
        old_count=$(dmesg -t | grep -c '^miel-cpuhp:' || :)
    fi
    echo "$2" >"$node"
    online=$(cat "$cpu/online")
    note AFTER "$1" "$2" "$online"
    test "$online" = "$3"
    if test "$board" = miel && test "$2" = 0;then
        # При ошибке прошивки не повторять CPU_ON вслепую.
        count=$(dmesg -t | grep -c '^miel-cpuhp:')
        test "$count" = "$((old_count + 1))"
        last=$(dmesg -t | grep '^miel-cpuhp:' | tail -n1)
        test "$last" = "miel-cpuhp: down CPU$1 status=0"
        note SIP_OK "$1"
    fi
}
restore() {
    # Ошибка журналирования не должна помешать возврату ядер.
    set +e
    for c in 6 7;do
        node=$cpu/cpu$c/online
        if test "$(cat "$node")" = 0;then
            note BEFORE restore "$c"
            echo 1 >"$node"
            note RESTORE "$c" "$(cat "$cpu/online")"
        fi
    done
    sync
}
check "$1"
sync
if test "$board" = virt;then trap restore EXIT;fi
trap 'exit 1' HUP INT TERM
transition 7 0 0-6
if test "$2" = abort;then exit 42;fi
if test "$2" = pair;then
    transition 6 0 0-5
    transition 6 1 0-6
fi
transition 7 1 0-7
trap - EXIT INT HUP TERM
check "$1"
note PASS "$2"
