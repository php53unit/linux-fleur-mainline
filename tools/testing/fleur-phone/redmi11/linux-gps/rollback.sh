#!/bin/bash
set -euo pipefail
base=/etc/systemd/system
cd /var/backups/fleur-gps-before-linux
systemctl --no-reload disable fleur-waygps.service
cp -a fleur-gnss.rc /var/lib/waydroid/overlay/vendor/etc/init/
cp -a config /var/lib/waydroid/lxc/waydroid/
cp -a fleur-{gps,epo}.service "$base/"
cp -a enabled /var/lib/fleur-gps/
for file in fleur-gnss-android.socket.d/80-linux.conf fleur-gnss.service.d/80-linux.conf fleur-mnld.service fleur-waygps.service; do
    if [[ -f "$base/$file" ]]; then mv "$base/$file" "${file//\//-}.disabled"; fi
done
echo 'Original settings restored for next boot'
