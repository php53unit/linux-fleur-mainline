#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
dest=/usr/local/lib/fleur-linux-gps
install -d -m755 "$dest"
install -m644 engine.py controller.py waygps.py runtime.py "$dest/"
cp -R --no-preserve=ownership runtime "$dest/"
chmod -R go-w "$dest"
systemd-run --quiet --pipe --wait --collect -p PrivateNetwork=yes -p PrivateTmp=yes -p ProtectHome=yes -p NoNewPrivileges=yes -p ProtectSystem=strict -p DevicePolicy=closed -p DeviceAllow="/dev/stpgps rw" /usr/bin/setpriv --reuid=1021 --regid=1021 --clear-groups /usr/bin/python3 -IB "$dest/engine.py" --test
