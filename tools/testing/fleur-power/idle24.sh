#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Сначала WFI. Каждый CPU отдельно должен вернуться из CPUOFF.
set -euo pipefail
export LC_ALL=C
base=/sys/devices/system/cpu
mark=/run/fleur-idle24
order=(4 5 7 1 2 3 6 0)
param=/sys/module/miel_pwrap/parameters/wake24
test "$(uname -r)" = 6.18.71-fleur
grep -qw androidboot.slot_suffix=_a /proc/cmdline
grep -qw cpuidle.off=0 /proc/cmdline
test "$(findmnt -n -o SOURCE /)" = /dev/sdc59
test -f "$param"
test "$(cat "$base/cpuidle/current_driver")" = psci_idle
test "$(cat "$base/cpuidle/current_governor")" = menu

rollback() {
    local n failed=0
    [[ -f $mark ]] || return 0
    for n in 0 6 3 2 1 7 5 4; do
        echo 1 > "$base/cpu$n/cpuidle/state1/disable" || failed=1
    done
    if ((failed));then echo V24_WFI_FAILED >&2;return 1;fi
    unlink "$mark"
    echo V24_WFI
}
if [[ ${1:-} == stop ]];then rollback;exit;fi
[[ ${1:-} == start && ! -e $mark ]]
declare -a temp=() rejected=() before=() us=()
# Резерв должен быть проверен в этой загрузке, оба фронта кнопки тоже.
grep -Eq 'irq=[1-9][0-9]* wake=1 active=1 keys=[1-9][0-9]* rtc=[1-9][0-9]* armed=0 saved=0 fault=0 err=0 top=0000 .* released=[1-9][0-9]* ' "$param"
[[ $(cat /sys/class/power_supply/miel_usb/online) == 0 ]]
[[ $(cat /sys/class/power_supply/miel_battery/capacity) -gt 30 ]]
for z in /sys/class/thermal/thermal_zone*; do
    read -r t < "$z/type"
    case $t in miel_a55) temp[0]="$z/temp";; miel_a76) temp[1]="$z/temp";; esac
done
[[ ${#temp[@]} == 2 ]]
check() {
    local t v bank reads waits recovered errors last i=0
    [[ $(cat "$base/online") == 0-7 ]]
    [[ $(cat /sys/module/miel_freq/parameters/thermal_limited) == N ]]
    [[ $(cat /sys/fs/ext4/sdc59/errors_count) == 0 ]]
    while read -r bank reads waits recovered errors last;do
        [[ $bank == "$i" && $errors == 0 && $reads =~ ^[1-9][0-9]*$ ]]
        ((++i))
    done </sys/module/miel_lvts/parameters/counters
    [[ $i == 2 ]]
    for t in "${temp[@]}";do
        read -r v < "$t"
        [[ $v =~ ^[0-9]+$ ]] && ((v>5000 && v<50000)) || return 1
    done
    read -r v < /sys/class/power_supply/miel_battery/temp
    [[ $v =~ ^[0-9]+$ ]] && ((v>50 && v<380)) || return 1
}
for n in "${order[@]}";do
    d=$base/cpu$n/cpuidle
    name=cpuoff_l
    if ((n>=6));then name=cpuoff_b;fi
    [[ ! -e $d/state2 && $(cat "$d/state0/name") == WFI ]]
    [[ $(cat "$d/state0/disable") == 0 && $(cat "$d/state1/name") == "$name" ]]
    [[ $(cat "$d/state1/disable") == 1 ]]
done
check
cancel_alarm() {
    if grep -q 'saved=1' "$param";then echo cancel > "$param";fi
    grep -q 'armed=0 saved=0 fault=0 err=0 top=0000' "$param"
}
trap 'rollback; cancel_alarm' EXIT
trap 'exit 1' TERM INT HUP
echo backup > "$param"
armed() {
    grep -q 'armed=1 saved=1 fault=0 err=0 top=0000 .*sck=0001 .*en=000d' "$param"
}
armed
umask 077
: > "$mark"
for n in "${order[@]}";do
    d=$base/cpu$n/cpuidle/state1
    read -r "rejected[$n]" < "$d/rejected"
    read -r "before[$n]" < "$d/usage"
    read -r "us[$n]" < "$d/time"
done
# Первому из двух ядер нужен второй кандидат для общего bc_hrtimer.
for n in "${order[@]}";do
    armed
    d=$base/cpu$n/cpuidle/state1
    if ((n==4));then echo 0 > "$base/cpu5/cpuidle/state1/disable";fi
    echo "V24_TRY CPU$n"
    if ((n!=5));then echo 0 > "$d/disable";fi
    for i in 1 2 3 4;do
        sleep 0.5
        [[ $(cat "$d/rejected") == "${rejected[n]}" ]]
        read -r after < "$d/usage"
        read -r now < "$d/time"
        if ((after>before[n] && now>us[n]));then break;fi
    done
    ((after>before[n] && now>us[n]))
    timeout 2 taskset -c "$n" /bin/true
    check
    echo "V24_IDLE CPU$n entries=$((after-before[n])) usec=$((now-us[n]))"
done
for n in "${order[@]}";do
    d=$base/cpu$n/cpuidle/state1
    [[ $(cat "$d/disable") == 0 && $(cat "$d/rejected") == "${rejected[n]}" ]]
done
check
armed
cancel_alarm
trap - EXIT TERM INT HUP
echo V24_IDLE_ACTIVE
