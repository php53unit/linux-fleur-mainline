#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# При раннем старте поставщик может ещё ожидать привязки зависимостей.
set -eu
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do
    if test -L /sys/bus/platform/devices/miel-vcn-supplies/driver &&
       test -L /sys/bus/platform/devices/miel-wifi-resources/driver; then
        exit 0
    fi
    if ! test -d /sys/module/miel_wifi_resources; then
        insmod /miel-wifi-resources.ko >/dev/null 2>&1 || :
    fi
    sleep 1
done
test -L /sys/bus/platform/devices/miel-vcn-supplies/driver &&
    test -L /sys/bus/platform/devices/miel-wifi-resources/driver
