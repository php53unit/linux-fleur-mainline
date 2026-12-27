#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Привязать закрытый локальный сокет к UID установленного APK и GeoClue."""
from pathlib import Path
import hashlib
import json
import os
import pwd
import subprocess
import sys
import tempfile


def check(result):
    if not result:
        sys.exit("Проверка окружения моста GNSS не прошла")


def run(*args):
    subprocess.run(args, check=True)


def write(path, data):
    path.parent.mkdir(mode=0o755, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fchmod(f.fileno(), 0o644)
        os.fsync(f.fileno())
    os.replace(f.name, path)


def sha(data):
    return hashlib.sha256(data).hexdigest()


wd = Path('/var/lib/waydroid/lxc/waydroid/config')
backup = Path('/var/backups/fleur-gnss412')
units = Path('/etc/systemd/system')
sockets = ['fleur-gnss-android.socket', 'fleur-gnss-geoclue.socket', 'fleur-gnss-state.socket']
service = 'fleur-gnss.service'
marker = backup / 'bridge.json'
files = [units / item for item in sockets + [service]]
files += [Path('/usr/local/lib/fleur-gnss/relay.py'), Path('/etc/geoclue/conf.d/90-fleur-gnss.conf')]

check(os.geteuid() == 0 and 'androidboot.slot_suffix=_a' in Path('/proc/cmdline').read_text().split())
check(Path('/.miel-ufs-ready').is_file() and Path('/run/fleur-ufs/root-map').is_file())
check(all(f.resolve() == f for f in files + [wd, backup]))
check(len(sys.argv) == 2 and sys.argv[1] in ['install', 'restore'])
original = (backup / 'installed.json').read_text()
if sys.argv[1] == 'restore':
    check(json.loads(marker.read_text()) == {str(f): sha(f.read_bytes()) for f in files + [wd]})
    config = (backup / 'pre-bridge.cfg').read_bytes()
    check(sha(config) == json.loads(original)[str(wd)])
    run('systemctl', 'disable', '--now', *sockets)
    run('systemctl', 'stop', service)
    write(wd, config)
    for f in files:
        f.unlink()
    run('systemctl', 'daemon-reload')
    marker.unlink()
    sys.exit()

check(not marker.exists() and not any(p.exists() for p in files))
config = wd.read_bytes()
check(json.loads(original)[str(wd)] == sha(config) and b'fleur-nmea' not in config)
pid = subprocess.check_output(['lxc-info', '-P', '/var/lib/waydroid/lxc', '-n', 'waydroid', '-pH'], text=True).strip()
check(pid.isdigit() and int(pid) > 1)
with open('/proc/' + pid + '/root/data/system/packages.list') as fd:
    app = [line.split()[1] for line in fd if line.startswith('org.fleur.gnss ')]
check(len(app) == 1 and 10000 <= int(app[0]) < 20000)
geoclue = pwd.getpwnam('geoclue').pw_uid
check(geoclue > 0)
addition = b'lxc.mount.entry = /run/fleur-gnss/android.sock dev/fleur-nmea none bind,create=file,optional 0 0\n'
write(backup / 'pre-bridge.cfg', config)
write(backup / 'bridge.py', Path(__file__).read_bytes())
created = []
try:
    for f in files:
        data = Path(f.name).read_bytes().replace(b'@ANDROID_UID@', app[0].encode())
        write(f, data.replace(b'@GEO_UID@', str(geoclue).encode()))
        created.append(f)
    run('systemd-analyze', 'verify', *(str(f) for f in files[:len(sockets) + 1]))
    run('systemctl', 'daemon-reload')
    run('systemctl', 'enable', '--now', *sockets)
    for name, user in [('android', int(app[0])), ('nmea', geoclue), ('state', 0)]:
        sock = Path('/run/fleur-gnss/' + name + '.sock')
        check(sock.is_socket() and sock.stat().st_uid == user and sock.stat().st_mode & 0o777 == 0o600)
    run('systemctl', 'start', service)
    run('systemctl', 'is-active', service, *sockets)
    write(wd, config + addition)
    write(marker, json.dumps({str(f): sha(f.read_bytes()) for f in files + [wd]}).encode())
except BaseException:
    write(wd, config)
    subprocess.run(['systemctl', 'disable', '--now', *sockets])
    subprocess.run(['systemctl', 'stop', service])
    for f in created:
        f.unlink(missing_ok=True)
    run('systemctl', 'daemon-reload')
    raise
print('GPS412_BRIDGE_INSTALLED')
