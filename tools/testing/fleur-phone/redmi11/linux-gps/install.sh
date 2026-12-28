#!/bin/bash
# Install for next boot. Do not interrupt an existing Waydroid session or log.
set -euo pipefail
cd "$(dirname "$0")"
base=/etc/systemd/system
config=/var/lib/waydroid/lxc/waydroid/config
rc=/var/lib/waydroid/overlay/vendor/etc/init/fleur-gnss.rc
old=/home/phosh/.local/share/waydroid/data/vendor/gps
backup=/var/backups/fleur-gps-before-linux
test -x /usr/local/lib/fleur-linux-gps/runtime/vendor/bin/mnld
test -c /dev/stpgps
grep -q '^service mnld ' "$rc"
grep -q '^lxc.mount.entry = /dev/stpgps ' "$config"
test ! -e "$backup"
install -d -m700 "$backup"
cp -a "$rc" "$config" "$base/fleur-gps.service" "$base/fleur-epo.service" /var/lib/fleur-gps/enabled "$backup/"
install -d -o 1021 -g 1021 -m700 /var/lib/fleur-mnld
for name in MNL_Config.xml EPO.DAT QEPO.DAT QEPO_BD.DAT QEPO_GA.DAT mtkgps.dat; do
    if [[ -f "$old/$name" && ! -L "$old/$name" ]]; then
        install -o 1021 -g 1021 -m600 "$old/$name" /var/lib/fleur-mnld/
    fi
done
install -m644 fleur-gnss.rc "$rc"
sed -i '\|^lxc.mount.entry = /dev/stpgps |d;\|^lxc.mount.entry = /run/fleur-gnss/android.sock |d' "$config"
install -m644 fleur-{gps,epo,mnld,waygps}.service "$base/"
install -Dm644 input.conf "$base/fleur-gnss-android.socket.d/80-linux.conf"
install -Dm644 relay.conf "$base/fleur-gnss.service.d/80-linux.conf"
systemctl --no-reload enable fleur-waygps.service
printf '1\n' > /var/lib/fleur-gps/enabled
echo 'Installed for next boot'
