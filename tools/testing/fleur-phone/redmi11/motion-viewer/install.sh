#!/bin/bash
set -eu
cd "$(dirname "$0")"
dest="$HOME/.local/lib/fleur-motion"
share="${XDG_DATA_HOME:-$HOME/.local/share}"
id=org.fleur.Motion
install -d "$dest" "$share/applications" "$share/icons/hicolor/scalable/apps"
install -m 644 domain.py walking.py fusion.py magnetometer.py application.py motion_cache.py storage.py geomap.py scene.py widgets.py viewer.py "$dest/"
install -m 644 "$id.svg" "$share/icons/hicolor/scalable/apps/"
cat > "$dest/$id.desktop" <<EOF
[Desktop Entry]
Name=Движение
Comment=Просмотр записей Log GPS, 3D и маршрута по шагам
Type=Application
Exec=/usr/bin/python3 -BEs "$dest/viewer.py"
Icon=$id
Categories=Utility;
Keywords=GPS;IMU;3D;Карта;Акселерометр;Гироскоп;Шаги;Компас;
Terminal=false
StartupNotify=true
EOF
desktop-file-validate "$dest/$id.desktop"
install -m 644 "$dest/$id.desktop" "$share/applications/"
unit=fleur-motion-compass.service
install -D -m 644 "$unit" "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit"
systemctl --user daemon-reload
systemctl --user enable "$unit"
systemctl --user restart "$unit"
