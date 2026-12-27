#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Одноразовая миграция. Не выгружаем активные модули.
set -euo pipefail
export LC_ALL=C
release=6.18.71-fleur
dir=/lib/modules/$release
backup=/var/backups/fleur-power-v24
conf=/etc/modules-load.d/fleur-waydroid.conf
test "$(uname -r)" = "$release"
grep -qw androidboot.slot_suffix=_a /proc/cmdline
test "$(findmnt -n -o SOURCE /)" = /dev/sdc59
cd "$dir"
net=(llc stp bridge veth xt_CHECKSUM)
restore() {
    test -e "$backup/ready"
    cp -a "$backup/modules.builtin" modules.builtin
    cp -a "$backup/fleur-waydroid" extra/
    cp -a "$backup/fleur-waydroid.conf" "$conf"
    depmod -a "$release"
}
if [[ ${1:-} == restore ]];then restore;exit;fi
[[ ${1:-} == apply && ! -e $backup ]]
sha256sum -c - <<'HASH'
64ea2c185d423c4f66b31a2da9ad7f8fe9f19574cfbbd6eba58e60dddaa75fe9  /etc/modules-load.d/fleur-waydroid.conf
1a89b560cf192dbeccecadb2ffe3ce94a43c21b96c7d1c4499aa7884c7ea4692  modules.builtin
HASH
config=$(zcat /proc/config.gz)
for feature in BRIDGE LLC STP VETH NETFILTER_XT_TARGET_CHECKSUM;do
    grep -qx "CONFIG_$feature=y" <<<"$config"
done
for m in "${net[@]}";do
    test -f "extra/fleur-waydroid/$m.ko"
    test "$(realpath "$(modinfo -n "$m")")" = "$(realpath "extra/fleur-waydroid/$m.ko")"
done
umask 077
mkdir -m 700 "$backup"
cp -a modules.builtin "$conf" "$backup/"
test "$(ls -A extra/fleur-waydroid | wc -l)" = 5
touch "$backup/ready"
mv extra/fleur-waydroid "$backup/fleur-waydroid"
trap 'restore' ERR
trap 'restore; exit 1' INT TERM
# Точное дополнение из modules.builtin этой конфигурации, FUSE остаётся внешним.
cat >> modules.builtin <<'BUILTIN'
kernel/drivers/net/veth.ko
kernel/net/llc/llc.ko
kernel/net/802/stp.ko
kernel/net/netfilter/xt_CHECKSUM.ko
kernel/net/bridge/bridge.ko
BUILTIN
echo '# v24: bridge, veth, xt_CHECKSUM built in' > "$conf"
umask 022
depmod -a "$release"
for m in "${net[@]}";do
    test "$(modinfo -n "$m")" = '(builtin)'
done
modprobe --show-depends fuse |grep -q 'extra/fuse.ko'
trap - ERR INT TERM
echo V24_MODULES_OK
