#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu

skip() {
    echo "TinySys skipped ($1)"
    exit 0
}

# Вторая попытка после частичного запуска недопустима до новой загрузки.
mod=/run/fleur-ufs/fleur_tinysys.ko
adapter=/usr/local/libexec/fleur-sensors/waydroid-sensord
grep -qw 'androidboot.slot_suffix=_a' /proc/cmdline || skip slot
test "$(findmnt -n -o SOURCE /)" = /dev/sdc59 || skip root
test "$(findmnt -n -o FSTYPE /run)" = tmpfs || skip runtime
sha256sum --check --status /usr/local/libexec/fleur-sensors/verified.sha256 || skip version
if ! test -d /sys/module/fleur_tinysys; then
    test -d /sys/module/conn405 || skip conn405
    test "$(cat /sys/devices/system/cpu/online)" = 0-7 || skip cpu
    grep -qE '^pin 180 .*180: 1' /sys/kernel/debug/pinctrl/10005000.pinctrl-pinctrl_paris/pins || skip pin180
    grep -qE 'gpio-200 .*fleur-md1-grid.*in +hi' /sys/kernel/debug/gpio || skip grid
    mkdir /run/fleur-ufs/tinysys-tried || skip attempted
    /usr/sbin/insmod "$mod" start=1 || skip probe
fi

# Два чтения с интервалом больше срока годности выборки драйвера.
for dev in /sys/bus/iio/devices/iio:device*; do
    test -r "$dev/name" && test "$(cat "$dev/name")" = fleur-nanohub || continue
    for pass in 1 2; do
        for sensor in accel anglvel; do
            for axis in x y z; do
                v=$(cat "$dev/in_${sensor}_${axis}_raw") || skip stale
                test "$v" -eq "$v" 2>/dev/null || skip format
            done
        done
        if test "$pass" = 1; then sleep 0.55; fi
    done
    test -x "$adapter" || skip adapter
    ln -s "$adapter" /run/fleur-sensors/waydroid-sensord
    echo "TinySys ready (accelerometer, gyroscope)"
    exit 0
done
skip iio
