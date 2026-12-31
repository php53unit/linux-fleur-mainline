#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверки образа Miel на virt без физического диска, сети и данных Debian."""
import argparse
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

from build import HERE, archive, boot, check, contents, tree

packer = runpy.run_path(str(HERE / 'pack-7.4.py'))
GUEST = b"""#!/bin/busybox sh
set -eu
export PATH=/bin
/bin/busybox --install -s /bin
fail() { echo "MIEL74_FAIL $1"; poweroff -f; exit 1; }
trap 'fail exit' EXIT
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /run
grep -aq linux,dummy-virt /proc/device-tree/compatible
for script in /phone-init /check-card /usb-open /platform /check; do sh -n "$script"; done
. /platform
if start_platform; then fail platform; fi
test ! -d /sys/module/miel_ufs_start
sh /test-platform
mkdir -p /run/fleur-ufs /run/systemd/system
sen=/newroot/usr/local/libexec/fleur-sensors
lte=/newroot/usr/local/lib/fleur-lte/boot-6.18.71-fleur
sys=/newroot/etc/systemd/system
mkdir -p "$sen" "$lte" "$sys/multi-user.target.wants"
cp /start "$sen/start"
cp /sd.service "$sys/miel-sd.service"
ln -s ../miel-sd.service "$sys/multi-user.target.wants/miel-sd.service"
case "$(cat /proc/cmdline)" in
    *invalid=1*)
        echo bad >"$sen/verified.sha256"
        echo bad >"$lte/ram-manifest.sha256"
        echo bad >"$sys/miel-sd.service"
        bad=1 ;;
    *)
        cp /old.sha256 "$sen/verified.sha256"
        cp /ram-manifest.sha256 "$lte/ram-manifest.sha256"
        bad=0 ;;
esac
stop_root() { fail "$1"; }
. /runtime
test -c /dev/uhid
test -c /dev/fuse
if [ "$bad" = 1 ]; then
    test ! -e /run/fleur-ufs/fleur_tinysys.ko
    test ! -e /run/fleur-ufs/boot-7.4.0-fleur
    test ! -e /run/systemd/system/miel-sd74.service
    echo MIEL74_REJECT_OK
else
    for f in modules.json fleur-ccci.ko fleur-md1-provider.ko fleur-md1-start.py ram-manifest.sha256; do
        cmp "/$f" "/run/fleur-ufs/boot-7.4.0-fleur/$f"
    done
    cmp /tiny74.sha256 "$sen/verified.sha256"
    head -1 "$sen/verified.sha256" | sha256sum -c -
    grep -q 'verified.sha256 ro,' /proc/self/mountinfo
    cmp /miel-sd.ko /run/fleur-ufs/miel-sd.ko
    cmp /miel-sd74.service /run/systemd/system/multi-user.target.wants/miel-sd74.service
    umount "$sen/verified.sha256"
    cmp /old.sha256 "$sen/verified.sha256"
    echo MIEL74_STAGE_OK
fi
trap - EXIT
poweroff -f
"""


def validate_gpio(dt):
    nodes = tree(dt)
    validate = packer['check_gpio']
    validate(nodes)
    for name, field, wrong in (
        ('/pinctrl', 'compatible', b'mediatek,mt6785-pinctrl\0'),
        ('/pinctrl', '#gpio-cells', struct.pack('>I', 3)),
        ('/scp_dvfs', 'vsram_chk_gpio', nodes['/pinctrl']['phandle'] + struct.pack('>II', 201, 0)),
    ):
        altered = {**nodes, name: {**nodes[name], field: wrong}}
        try:
            validate(altered)
        except ValueError:
            continue
        raise ValueError('пропущено несовпадение ' + field)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    kernel, ram, dt = boot.unpack(args.image.read_bytes())
    validate_gpio(dt)
    fs = contents(ram)
    runtime = (HERE / 'runtime-7.4.sh').read_bytes()
    check(fs['init'][1].count(runtime) == 1, 'вставка в init')
    for name, (_, data) in fs.items():
        if name.endswith('.ko'):
            packer['check_ko'](name, data)
    for name, value in json.loads(fs['modules.json'][1]).items():
        check(sha256(fs[name][1]).hexdigest() == value, name)
    # В госте только загрузочные сценарии, модули и синтетические данные.
    guest = {n: (0o40755, b'') for n in ('bin', 'dev', 'proc', 'sys', 'run', 'newroot')}
    for n in ('bin/busybox', 'check', 'check-card', 'platform', 'usb-open', 'tiny74.sha256',
              'modules.json', 'fleur-md1-provider.ko', 'fleur-ccci.ko', 'fleur-md1-start.py',
              'miel-sd74.service', 'miel-sd.ko', 'fleur_tinysys.ko', 'uhid.ko', 'fuse.ko'):
        guest[n] = fs[n]
    guest['test-platform'] = (0o100600, (HERE / 'test-platform-7.4.sh').read_bytes())
    guest['phone-init'] = fs['init']
    guest['init'] = (0o100700, GUEST)
    guest['runtime'] = (0o100600, runtime)
    guest['old.sha256'] = (0o100600,
        b'434ae0f734c94d06726ca96e58215374cc4ff994668783877ff25d6dd5901d8c'
        b'  /run/fleur-ufs/fleur_tinysys.ko\n' + fs['tiny74.sha256'][1].split(b'\n', 1)[1])
    guest['ram-manifest.sha256'] = (0o100600,
        b'5a7f6e6d13be504e90b2806961e955c8a3f801315c9e5d94e054095397c6dfeb\n')
    guest['start'] = (0o100700, (HERE.parents[1] / 'fleur-sensors/start452.sh').read_bytes())
    sd = HERE.parents[1] / 'fleur-phone/installed/microsd/miel-sd.service'
    guest['sd.service'] = (0o100600, sd.read_bytes())
    args.output.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp) / 'Image'
        image.write_bytes(gzip.decompress(kernel))
        rd = Path(tmp) / 'guest.gz'
        rd.write_bytes(archive(guest))
        for bad, marker in enumerate(('MIEL74_STAGE_OK', 'MIEL74_REJECT_OK')):
            cmd = [os.getenv('QEMU', 'qemu-system-aarch64'), '-machine', 'virt',
                   '-cpu', 'cortex-a76', '-m', '768', '-nic', 'none', '-nographic',
                   '-no-reboot', '-monitor', 'none', '-kernel', image, '-initrd', rd,
                   '-append', f'console=ttyAMA0 rdinit=/init panic=-1 invalid={bad}']
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
            (args.output / (marker + '.log')).write_bytes(result.stdout)
            check(result.returncode == 0 and marker.encode() in result.stdout
                  and b'MIEL74_UFS_TEST_OK' in result.stdout and
                  not any(x in result.stdout for x in (b'MIEL74_FAIL', b'Kernel panic', b'WARNING:',
                                                         b'Unknown symbol', b'BUG:')), marker)
            print(marker)


if __name__ == '__main__':
    main()
