#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Временный тест Xiaomi GPS HAL без публикации сервиса GNSS в VINTF."""
import json
import os
import subprocess
import sys
from pathlib import Path
from android420 import check, digest, l1_config, profile, write, main as check_previous

ROOT = Path('/var/lib/waydroid')
V = ROOT/'overlay/vendor'
BACKUP = Path('/var/backups/fleur-gnss412/l1-v21')
CFG = ROOT/'lxc/waydroid/config'
PORT = Path('/sys/module/conn405/parameters')
RC = V/'etc/init/fleur-gnss.rc'
SHIM = V/'lib64/fleur-gnss/libfleur-gnss-cxx.so'
MODULE = V/'bin/fleur-gps421'
XML = V/'etc/MNL_Config.xml'
FILES = (RC, SHIM, MODULE, XML)

def main(action):
    check(os.getuid() == 0 and 'androidboot.slot_suffix=_a' in Path('/proc/cmdline').read_text().split()
          and Path('/.miel-ufs-ready').exists(), 'Нужен UFS A')
    check(all(p.resolve() == p for p in [*FILES, CFG, BACKUP]), 'Пути изменены')
    check(subprocess.check_output(['lxc-info','-P',str(ROOT/'lxc'),'-n','waydroid','-sH'],
                                  text=True).strip() == 'STOPPED', 'Waydroid активен')
    if action == 'restore':
        old = (BACKUP/'config').read_bytes()
        saved = json.loads((BACKUP/'installed.json').read_text())
        check(all(digest(p.read_bytes()) == saved[p.name] for p in [*FILES, CFG]) and
              digest(old) == saved['before'], 'Изменения после установки')
        write(CFG, old)
        for p in FILES:
            p.unlink()
        return
    check(action in ('install','check') and not BACKUP.exists(), 'Нужна чистая конфигурация')
    check_previous('check-base')
    check(b'mediatek,mt6781' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),
          'Нужен MT6781')
    check((PORT/'gps420_l1').read_text().startswith('adie=6631 ') and
          (PORT/'gps412_state').read_text().strip() in ('ready','l1=0,l5=0')
          and Path('/dev/stpgps').is_char_device() and not Path('/dev/stpgps2').exists(),
          'Нет свободного L1 MT6631')
    check(all(not p.exists() and not (ROOT/'overlay_rw'/p.relative_to(ROOT/'overlay')).exists()
              for p in FILES), 'Конфликт файлов')
    old = CFG.read_bytes()
    data = {CFG:l1_config(old), XML:profile(Path('MNL_Config.xml').read_bytes()),
            MODULE:Path(MODULE.name).read_bytes(), SHIM:Path(SHIM.name).read_bytes(),
            RC:Path('test421.rc').read_bytes()}
    check(digest(data[MODULE]) == '4619b07afa115049d65364cb82d100eb79933a66c0f3bb221647d9f21ce92446',
          'Неизвестная сборка')
    if action == 'check':
        return
    BACKUP.mkdir(mode=0o700)
    write(BACKUP/'config', old, 0o600)
    saved = {p.name:digest(value) for p,value in data.items()}
    saved['before'] = digest(old)
    write(BACKUP/'installed.json', json.dumps(saved).encode(), 0o600)
    installed = []
    try:
        for p,value in data.items():
            write(p,value,0o755 if p == MODULE else 0o644)
            installed.append(p)
            check(digest(p.read_bytes()) == saved[p.name], p.name)
    except BaseException:
        write(CFG,old)
        for p in installed:
            if p != CFG:
                p.unlink()
        raise

if __name__ == '__main__':
    main(sys.argv[1])
    print('GNSS421', sys.argv[1], 'OK')
