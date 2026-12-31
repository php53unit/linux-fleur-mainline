#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
[ ! -e /sys/module/miel_ufs_start ]
[ ! -e /sys/module/miel_ufs_clocks ]
[ "$(tr -d '\000' </proc/device-tree/ufshci@11270000/status)" = disabled ]
insmod /miel-pwrap.ko
insmod /miel-sd.ko
i=0
while [ ! -b /dev/mmcblk0p1 ]; do
    i=$((i+1))
    [ "$i" -lt 20 ]
    sleep 1
done
# Контроллер и CID сверяются до чтения каких-либо данных раздела.
sh /card-identity
blockdev --setro /dev/mmcblk0p1
blockdev --setro /dev/mmcblk0
sh /sd-check
