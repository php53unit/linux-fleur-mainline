#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
[ "$(uname -r)" = 6.18.71-fleur ]
tr '\000' '\n' </proc/device-tree/compatible | grep -qx xiaomi,miel
tr '\000' '\n' </proc/device-tree/compatible | grep -qx mediatek,mt6781
test "$(tr -d '\000' </proc/device-tree/chosen/xiaomi,miel-v9-root)" = msdc1
for name in infracfg_ao@10001000 ufs_mphy@11cc0000 ufshci@11270000; do
    test "$(tr -d '\000' </proc/device-tree/$name/status)" = disabled
done
n=0
while :; do
    for node in /sys/class/udc/musb-hdrc /sys/class/udc/musb-hdrc.*; do
        [ -e "$node" ] && break 2
    done
    n=$((n + 1))
    [ "$n" -lt 25 ]
    sleep 1
done
g=/sys/kernel/config/usb_gadget/miel
mkdir "$g"
cd "$g"
echo 0x1d6b >idVendor
echo 0x0104 >idProduct
echo 0x0200 >bcdUSB
echo high-speed >max_speed
echo 0xef >bDeviceClass
echo 2 >bDeviceSubClass
echo 1 >bDeviceProtocol
mkdir strings/0x409 configs/c.1 functions/acm.usb0
echo 'Miel lab' >strings/0x409/manufacturer
echo 'Miel USB inventory A' >strings/0x409/product
echo 100 >configs/c.1/MaxPower
ln -s "$g/functions/acm.usb0" configs/c.1/acm.usb0
stty -F /dev/ttyGS0 raw -echo
echo "${node##*/}" >UDC
