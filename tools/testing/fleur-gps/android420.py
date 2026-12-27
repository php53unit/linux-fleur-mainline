#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Включение штатного GNSS L1 на UFS A после v19 при остановленном Waydroid."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET


def check(condition, why):
    if not condition:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def profile(data):
    check(digest(data) == 'c4a7bfe324d9a8974625fb713b6338958c34545385e1483a5f8fc0875c28bfb7',
          'Неизвестная версия MNL_Config.xml')
    start = data.index(b'<feature>L1Only')
    end = data.index(b'</feature>', start)
    section = data[start:end]
    for tag in (b'config', b'setting'):
        pattern = b'<' + tag + b'>0</' + tag + b'>'
        check(section.count(pattern) == 1, 'Неожиданный формат L1Only')
        section = section.replace(pattern, pattern.replace(b'>0<', b'>1<'))
    result = data[:start] + section + data[end:]
    opts = [f for f in ET.fromstring(result).findall('feature') if f.text.strip() == 'L1Only']
    check(len(opts) == 1 and all(opts[0].findtext(t) == '1' for t in ('config', 'setting')), 'L1Only')
    return result


def l1_config(data):
    # create=file для отсутствующего L5 создаёт в госте обычный пустой файл.
    bind = b'lxc.mount.entry = /dev/stpgps2 dev/stpgps2 none bind,create=file,optional 0 0\n'
    check(data.count(bind) == 1 and data.count(b'/dev/stpgps ') == 1 and
          b'/dev/ccci' not in data and b'/run/fleur-gnss/android.sock' in data, 'LXC')
    return data.replace(bind, b'')


def write(path, data, mode=0o644):
    check(path.resolve() == path, 'Недопустимая ссылка')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fchmod(f.fileno(), mode)
        os.fsync(f.fileno())
    os.replace(f.name, path)


def service_config(rc):
    # У mnld и HIDL разные зависимости. Замена системной libc++ не требуется.
    header = b'on post-fs-data\n'
    env = b'setenv LD_LIBRARY_PATH /vendor/lib64/fleur-gnss'
    entry = b'service vendor.gnss-default /vendor/bin/hw/android.hardware.gnss-service.mediatek'
    check(rc.count(header) == rc.count(entry) == 1 and rc.count(env) == 2, 'Службы GPS')
    init, hal = rc.split(entry)
    check(init.count(env) == hal.count(env) == 1, 'Окружение GNSS')
    init = init.replace(header, header +
        b'    setprop persist.vendor.connsys.chipid 0x6781\n'
        b'    setprop vendor.connsys.adie.chipid 0x6631\n'
        b'    setprop vendor.connsys.driver.ready yes\n')
    init = init.replace(env, b'setenv LD_PRELOAD /vendor/lib64/fleur-gnss/libfleur-gnss-cxx.so')
    hal = hal.replace(env, b'setenv LD_PRELOAD /vendor/lib64/fleur-gnss/libc++.so:'
                      b'/vendor/lib64/fleur-gnss/libhidlbase.so')
    return (init + b'service vendor.gnss-default /vendor/bin/hw/fleur-hidl421\n'
            b'    setenv LD_LIBRARY_PATH /vendor/lib64/hw:/vendor/lib64/fleur-gnss' + hal)


def main(action):
    check(os.getuid() == 0 and 'androidboot.slot_suffix=_a' in Path('/proc/cmdline').read_text().split()
          and Path('/.miel-ufs-ready').is_file(), 'Нужен UFS A')
    wd = Path('/var/lib/waydroid')
    backup = Path('/var/backups/fleur-gnss412')
    base = backup / 'l1-v20'
    vendor = wd / 'overlay/vendor/etc'
    lxc = wd / 'lxc/waydroid/config'
    files = {vendor / 'init/fleur-gnss.rc': 'f17df6e185661b1fcd9384276370e3ffcebd1160a23d7f8680044e5e2269ca1d',
             vendor / 'vintf/manifest/gnss-mtk.xml': 'd13e1e03d7a8fa64b57fd85b1792637ff6aede5e265f7d19b48c882eff58ac70',
             vendor / 'vintf/manifest/gnss@2.1-service.xml': 'a12da17c3bfcba05f8a92c304a694e080244b34c1f88abb61d5351340493c505'}
    launcher = vendor.parent/'bin/hw/fleur-hidl421'
    check(launcher.resolve() == launcher, 'Путь HIDL')
    core = vendor.parent/'lib64/fleur-gnss/libhidlbase.so'
    check(core.resolve() == core, 'Путь HIDL')
    xml = vendor / 'MNL_Config.xml'
    shim = vendor.parent / 'lib64/fleur-gnss/libfleur-gnss-cxx.so'
    check(shim.resolve() == shim, 'Путь совместимости')
    check(all(p.resolve() == p for p in [*files, xml, lxc, base]), 'Путь оверлея')
    if action != 'check':
        check(subprocess.check_output(['lxc-info', '-P', str(wd/'lxc'), '-n', 'waydroid', '-sH'],
                                      text=True).strip() == 'STOPPED', 'Остановите Waydroid')
    if action == 'restore':
        saved = json.loads((base / 'hashes.json').read_text())
        if core.name in saved:
            files[core] = saved[core.name]
        if launcher.name in saved:
            files.pop(vendor/'vintf/manifest/gnss-mtk.xml')
            files[launcher] = saved[launcher.name]
        if shim.name in saved:
            files[shim] = saved[shim.name]
        check(all(digest(p.read_bytes()) == saved[p.name] for p in [*files, xml, lxc]), 'Файлы менялись')
        original = (base / 'config').read_bytes()
        check(digest(original) == saved['before'], 'Копия LXC')
        for p in [*files, xml]:
            p.unlink()
        write(lxc, original)
        return
    check(action in ('check', 'check-base', 'install') and not base.exists(), 'Этап v20 уже установлен')
    # bridge.json учитывает добавление локального сокета поверх исходного LXC.
    source = {**json.loads((backup/'installed.json').read_bytes()),
              **json.loads((backup/'bridge.json').read_bytes())}
    check(str(lxc) in source and all(digest(Path(p).read_bytes()) == expected
                                    for p, expected in source.items()), 'Изменения после v19')
    old = lxc.read_bytes()
    new = l1_config(old)
    data = {p: (backup / ('aidl-test' if p.name == 'gnss-mtk.xml' else
            'hold-until-gnss-ready') / p.name).read_bytes() for p in files}
    check(all(digest(data[p]) == sha for p, sha in files.items()), 'Манифесты или служба GNSS')
    if action == 'check-base':
        return
    data[shim] = Path(shim.name).read_bytes()
    check(digest(data[shim]) == '2531ef0fadd4bd22e6982db9c7aede122212e4e1f7f2e12329d2eb3ffe736ad6',
          'Ожидается проверенная сборка ARM64')
    # Публикуем только реально обслуживаемый интерфейс HIDL 2.1.
    data.pop(vendor/'vintf/manifest/gnss-mtk.xml')
    rc = vendor / 'init/fleur-gnss.rc'
    data[rc] = service_config(data[rc])
    check(digest((core.parent/'libc++.so').read_bytes()) ==
          '1cae598ca13f8c6081edfeb7d112991dd00c4dc9cd553ea55e464d5625039f7e', 'libc++ Xiaomi')
    data[core] = Path(core.name).read_bytes()
    check(digest(data[core]) == 'c4469a510ebd075799adb91acad90eb968220cf2f980f2681931e19af8f7b825',
          'Ожидается libhidlbase из комплекта Xiaomi')
    data[launcher] = Path(launcher.name).read_bytes()
    check(digest(data[launcher]) == '7411164602bfcdfa29641126e9a7912a74bda0cf90bc5441611dc92ff1ef442f',
          'Неизвестная сборка HIDL')
    data[xml] = profile(Path('MNL_Config.xml').read_bytes())
    check(all(not p.exists() and not (wd/'overlay_rw'/p.relative_to(wd/'overlay')).exists()
              for p in data), 'Конфликт файлов')
    if action == 'check':
        return
    check(Path('/sys/module/conn405/parameters/gps420_l1').read_text().startswith('adie=6631 ')
          and Path('/dev/stpgps').is_char_device() and not Path('/dev/stpgps2').exists(),
          'Нет подтверждения MT6631')
    check(b'mediatek,mt6781' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0')
          and Path('/sys/module/conn405/parameters/gps412_state').read_text().strip()
          in ('ready', 'l1=0,l5=0'), 'Нужен MT6781 и свободный L1')
    base.mkdir(mode=0o700)
    write(base/'config', old, 0o600)
    hashes = {p.name: digest(v) for p, v in data.items()}
    hashes.update(before=digest(old), config=digest(new))
    write(base/'hashes.json', json.dumps(hashes).encode(), 0o600)
    written = []
    try:
        write(lxc, new)
        for p, value in data.items():
            write(p, value, 0o755 if p == launcher else 0o644)
            written.append(p)
            check(digest(p.read_bytes()) == hashes[p.name], p.name)
        os.sync()
    except BaseException:
        for p in written:
            p.unlink()
        write(lxc, old)
        raise


if __name__ == '__main__':
    main(sys.argv[1])
    print('GNSS420', sys.argv[1], 'OK')

