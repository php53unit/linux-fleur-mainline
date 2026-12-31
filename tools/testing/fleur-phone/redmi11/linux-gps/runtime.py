"""Copy just the Miel GNSS runtime from a mounted Waydroid image."""
from pathlib import Path
import re
import shutil
import subprocess
import sys

LIBS = '/vendor/lib64:/apex/com.android.vndk.current/lib64:/system/lib64:/apex/com.android.runtime/lib64/bionic'
PRELOAD = '/vendor/lib64/fleur-gnss/libfleur-gnss-cxx.so'
LINKER = '/apex/com.android.runtime/bin/linker64'
DAEMON = '/vendor/bin/mnld'


def extract(root, target):
    listing = subprocess.check_output([
        'bwrap', '--ro-bind', root, '/', '--ro-bind', root/'system/apex', '/apex',
        '--proc', '/proc', '--dev', '/dev', '--clearenv',
        '--setenv', 'LD_LIBRARY_PATH', LIBS, '--setenv', 'LD_PRELOAD', PRELOAD,
        LINKER, '--list', DAEMON], text=True)
    paths = set(re.findall(r'=> (/[^ ]+)', listing))
    if '/vendor/lib64/libmnl.so' not in paths:
        raise RuntimeError(listing)
    for path in paths | {LINKER, DAEMON, PRELOAD}:
        src = root / ('system' if path.startswith('/apex/') else '') / path[1:]
        dst = target / path[1:]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        dst.chmod(0o755 if path in (LINKER, DAEMON) else 0o644)
    shutil.copyfile(Path(__file__).with_name('properties.so'), target/'properties.so')
    for name in ('proc','dev','data','system/bin','sys'):
        (target/name).mkdir(parents=True, exist_ok=True)


if __name__ == '__main__':
    extract(Path('/var/lib/waydroid/rootfs'), Path(sys.argv[1]))
