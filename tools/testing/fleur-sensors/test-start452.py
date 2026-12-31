#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверка скрипта запуска на временных файлах, без системных вызовов к модулю."""
import hashlib
import re
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).with_name('start452.sh').read_text()
with tempfile.TemporaryDirectory() as root:
    base = Path(root)

    def put(path, contents='', mode=0o600):
        p = base / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(contents)
        p.chmod(mode)
        return p

    # Переносим абсолютные пути в макет. Настоящего insmod в PATH нет.
    src = re.sub(r'/(?:sys|proc|usr|run)/', lambda m: root + m[0], src)
    assert ' /usr/sbin/insmod' not in src
    bindir = base / 'bin'
    bindir.mkdir()
    for name in ('grep', 'sha256sum', 'cat', 'sleep', 'mkdir', 'ln'):
        (bindir / name).symlink_to('/usr/bin/' + name)
    put('bin/findmnt', '#!/bin/sh\ncase "$4" in /) echo /dev/sdc59;; *) echo tmpfs;; esac\n', 0o700)
    calls = base / 'calls'
    put('usr/sbin/insmod', f'#!/bin/sh\necho "$2" >> {calls}\n', 0o700)
    slot = put('proc/cmdline', 'androidboot.slot_suffix=_b')
    mod = put('run/fleur-ufs/fleur_tinysys.ko', 'verified')
    lib = 'usr/local/libexec/fleur-sensors/'
    hal = put(lib + 'waydroid-sensord', 'adapter', 0o700)
    put(lib + 'verified.sha256', ''.join(
        f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p}\n' for p in (mod, hal)))
    out = base / 'run/fleur-sensors/waydroid-sensord'
    out.parent.mkdir()
    (base / 'sys/module/conn405').mkdir(parents=True)
    put('sys/devices/system/cpu/online', '0-7')
    put('sys/kernel/debug/pinctrl/10005000.pinctrl-pinctrl_paris/pins', 'pin 180 (GPIO180) 180: 1')
    grid = put('sys/kernel/debug/gpio', 'gpio-200 (fleur-md1-grid) in lo')

    def check(reason):
        p = subprocess.run(['/bin/sh', '-eu'], input=src, text=True, capture_output=True,
                           env={'PATH': str(bindir)}, timeout=4, check=True)
        assert reason in p.stdout, (reason, p.stdout, p.stderr)
        assert out.is_symlink() == (reason == 'ready'), reason

    check('slot')
    slot.write_text('androidboot.slot_suffix=_a')
    mod.write_text('other')
    check('version')
    mod.write_text('verified')
    check('grid')
    assert not calls.exists()
    grid.write_text('gpio-200 (fleur-md1-grid) in hi')
    check('iio')
    check('attempted')
    (base / 'sys/module/fleur_tinysys').mkdir()
    dev = 'sys/bus/iio/devices/iio:device3/'
    name = put(dev + 'name', 'model-dual')
    check('iio')
    name.write_text('fleur-nanohub')
    check('stale')
    for sensor in ('accel', 'anglvel'):
        for axis in 'xyz':
            put(f'{dev}in_{sensor}_{axis}_raw', '-5\n')
    z = put(dev + 'in_anglvel_z_raw', 'error')
    check('format')
    z.write_text('0')
    check('ready')
    assert out.resolve() == hal and calls.read_text() == 'start=1\n'
    print('FLEUR_START_OK slot version power once missing stale format six_axes')
