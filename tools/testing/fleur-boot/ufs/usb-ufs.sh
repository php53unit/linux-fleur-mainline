#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
[ ! -e /sys/module/miel_pwrap ] && [ ! -e /sys/module/miel_sd ] || exit 1
[ ! -e /root-map ]
echo 'MIEL UFS PREPARE'
insmod /miel-ufs-start.ko
stage=/sys/module/miel_ufs_start/parameters/stage
echo 'MIEL UFS INFRA'
echo 1 >"$stage"
insmod /miel-ufs-clocks.ko
test -d /sys/bus/platform/drivers/miel-ufs-clocks/*ufs-clocks
echo 'MIEL UFS PHY'
echo 2 >"$stage"
test -L /sys/bus/platform/devices/11cc0000.ufs_mphy/driver
echo 'MIEL UFS HCI'
sleep 1
echo 3 >"$stage"
echo 'MIEL UFS ENUM'
sh /check
echo 'MIEL UFS COMPLETE'
