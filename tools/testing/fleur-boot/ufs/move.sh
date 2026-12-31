#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Единый путь выбора физического раздела. Никаких имён от клиента.
set -eu
. /platform
reject() { echo "MIEL FAIL $1"; exit 1; }
[ ! -e /root-map ] && [ ! -e /sys/module/miel_sd ] || reject conflict
sh /check >/run/layout || { cat /run/layout; reject inventory; }
cmp -s /run/layout /move.map || reject layout
read -r prefix kind uuid start size total </move.map
[ "$prefix $kind" = "MIEL-UFS MAP" ] || reject map
dev=
for disk in /sys/block/*; do
    is_ufs "$disk" || continue
    node=$disk/${disk##*/}59
    [ -f "$node/partition" ] || continue
    grep -qx "PARTUUID=$uuid" "$node/uevent" || continue
    [ -z "$dev" ] || reject duplicate
    part=$node
    parent=$disk
    dev=/dev/${part##*/}
    whole=/dev/${parent##*/}
done
[ -b "$dev" ] || reject device
[ "$(cat "$part/start") $(cat "$part/size") $(cat "$parent/size")" = "$start $size $total" ] || reject geometry
[ "$(blockdev --getro "$whole")$(blockdev --getro "$dev")" = 11 ] || reject unlocked
[ "$(cat "$part/partition")" = 59 ] && grep -qx PARTNAME=userdata "$part/uevent" || reject identity
[ -z "$(ls -A "$part/holders")" ] || reject busy
if grep -q " $(cat "$part/dev") " /proc/self/mountinfo; then reject mounted; fi

# Даже при совпадении PARTUUID запрещаем запись при пересечении с любым соседом.
siblings() {
    for entry in "$parent"/*/partition; do
        [ -f "$entry" ] || continue
        other=${entry%/*}
        [ "$other" != "$part" ] || continue
        [ "$(blockdev --getro /dev/${other##*/})" = 1 ] || reject sibling
        a=$(cat "$other/start")
        b=$(cat "$other/size")
        [ "$((a+b))" -le "$start" ] || [ "$a" -ge "$((start+size))" ] || reject overlap
    done
}
siblings
if ! grep -q ' /sys/kernel/debug debugfs ' /proc/mounts; then
    mount -t debugfs -o ro,nosuid,nodev,noexec debugfs /sys/kernel/debug || reject debugfs
fi
set -- "$1" /sys/kernel/debug/ufshcd/*/stats
[ "$#" = 2 ] && [ -r "$2" ] || reject stats
stats=$2
snapshot() {
    cat "$stats" >"$1"
    [ "$(wc -l <"$1")" -eq 13 ] || reject counters
    cat "$parent/device/ioerr_cnt" >>"$1"
    cat "$part/stat" | awk '{ print $5, $7, $12, $14 }' >>"$1"
}
# Счётчики сброса могут быть ненулевыми со старта. Сравниваем с началом прогона.
case "$1" in
    test|verify|probe)
        snapshot /run/before
        if [ "$1" = test ]; then
            rm -f /run/passed
            awk 'NR<=13 && !/Resets/ && $NF!=0 {exit 1}' /run/before || reject baseline
        fi
        /move-io "$1" "$dev" "$size"
        snapshot /run/after
        cmp -s /run/before /run/after || reject io-errors
        echo 'MIEL COUNTERS STABLE'
        if [ "$1" = probe ]; then
            touch /run/probed
        fi
        if [ "$1" = test ]; then
            cp /run/after /run/passed
        fi ;;
    load)
        [ -f /run/probed ] && [ -f /run/passed ] || reject untested
        snapshot /run/current
        cmp -s /run/current /run/passed || reject changed
        rm -f /run/passed
        lock() {
            blockdev --setro "$dev" && blockdev --setro "$whole" &&
                [ "$(blockdev --getro "$whole")$(blockdev --getro "$dev")" = 11 ]
        }
        trap 'lock || echo "MIEL FAIL relock"' EXIT
        blockdev --setrw "$whole"
        siblings
        blockdev --setrw "$dev"
        /move-io load "$dev" "$size"
        lock || reject relock
        trap - EXIT
        snapshot /run/after
        head -n 14 /run/current > /run/base-errors
        head -n 14 /run/after > /run/done-errors
        cmp -s /run/base-errors /run/done-errors || reject write-errors
        echo 'MIEL LOCKED'
        sh /move verify ;;
    *) reject operation ;;
esac
