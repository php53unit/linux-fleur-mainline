#!/bin/bash
# Устанавливать на Redmi после запуска miel-usb. Доступ по ключу со всех адресов.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
test "$(id -u)" = 0
test ! -e /etc/ssh/miel-wifi.conf
test ! -e /etc/systemd/system/miel-wifi-ssh.service
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
python3 - "$tmp" <<'PY'
import sys
from pathlib import Path
s = Path('/etc/ssh/miel_sshd_config').read_text()
for old, new in [('ListenAddress 192.168.231.2', 'ListenAddress 192.168.1.58'),
                 ('AllowUsers root@192.168.231.1', 'AllowUsers root')]:
    if s.count(old) != 1:
        raise SystemExit('Неожиданная конфигурация SSH')
    s = s.replace(old, new)
Path(sys.argv[1]).write_text(s)
PY
/usr/sbin/sshd -t -f "$tmp"
install -m 600 "$tmp" /etc/ssh/miel-wifi.conf
install -m 644 "$lab/miel-wifi-ssh.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now --no-block miel-wifi-ssh.service
