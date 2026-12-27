#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Установка при остановке или перед перезагрузкой контейнера, только UFS A."""
from pathlib import Path
import os, sys, json, hashlib, shutil, tempfile, grp, subprocess

def check(value):
    if not value:
        raise RuntimeError("Не подтверждены условия установки GNSS")

def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        os.fchmod(f.fileno(),0o644)
    os.replace(f.name,path)

r=Path('/var/lib/waydroid')
base=Path('/var/backups/fleur-gnss412')
overlay=r/'overlay/vendor'
cfg=r/'waydroid.cfg'
lxc=r/'lxc/waydroid/config'
rule=Path('/etc/udev/rules.d/81-fleur-gnss.rules')
files=[cfg,lxc,rule]
check(os.getuid()==0 and Path('/proc/cmdline').read_text().split().count("androidboot.slot_suffix=_a")==1)
check(Path('/run/fleur-ufs/root-map').is_file() and Path('/.miel-ufs-ready').is_file())
check(all(f.resolve()==f for f in files+[base,overlay]))
check(len(sys.argv)==2 and sys.argv[1] in ('install','restore'))
if sys.argv[1]=='restore':
    listing=json.loads((base/'installed.json').read_text())
    check(all(digest(Path(k))==v for k,v in listing.items()))
    for f in (cfg,lxc):
        replace(f,(base/f.name).read_bytes())
    rule.unlink()
    for k in listing:
        path=Path(k)
        if overlay in path.parents:
            path.unlink()
    print('GNSS412 restored')
    sys.exit()
check(not base.exists() and not rule.exists() and not any(overlay.iterdir()))
check(not any(f.is_file() for f in (r/'overlay_rw').rglob('*')))
check(not any(g.gr_gid==1021 for g in grp.getgrall()))
src=Path('vendor')
items=[p for p in src.rglob('*') if not p.is_dir()]
check(all(src/'lib64/hw'/name in items for name in (
    'gps.default.so', 'android.hardware.gnss@2.1-impl-mediatek.so')))
check(len(items)==25 and all(p.is_file() and not p.is_symlink() for p in items))
check(all(not (r/'rootfs'/p).exists() for p in items))
check(cfg.read_bytes().count(b'mount_overlays = False')==1)
check(b'lxc.include = /var/lib/waydroid/lxc/waydroid/config_nodes' in lxc.read_bytes())
check(b'stpgps' not in lxc.read_bytes() and b'/dev/ccci' not in lxc.read_bytes())
base.mkdir(mode=0o700)
for f in (cfg,lxc):
    shutil.copyfile(f,base/f.name)
shutil.copyfile(Path(__file__),base/'install.py')
mounts=''.join('lxc.mount.entry = /dev/'+n+' dev/'+n+' none bind,create=file,optional 0 0\n'
               for n in ('stpgps','stpgps2'))
rules=''.join('SUBSYSTEM=="misc", KERNEL=="'+n+'", GROUP="1021", MODE="0660"\n'
              for n in ('stpgps','stpgps2'))
created=[]
try:
    for p in items:
        dst=r/'overlay'/p
        dst.parent.mkdir(parents=True,exist_ok=True)
        check(dst.resolve()==dst and not dst.exists())
        shutil.copyfile(p,dst)
        created.append(dst)
        dst.chmod(0o755 if 'bin' in p.parts else 0o644)
        check(digest(p)==digest(dst))
    replace(rule,rules.encode())
    replace(lxc,lxc.read_bytes()+b'\n# Fleur GPS L1/L5\n'+mounts.encode())
    replace(cfg,cfg.read_bytes().replace(b'mount_overlays = False',b'mount_overlays = True'))
    listing={str(f):digest(f) for f in files+created}
    (base/'installed.json').write_text(json.dumps(listing))
    os.sync()
except BaseException:
    for f in (cfg,lxc):
        replace(f,(base/f.name).read_bytes())
    rule.unlink(missing_ok=True)
    for f in created:
        f.unlink(missing_ok=True)
    raise
print('GNSS412 installed',len(created),'files, backup',base)

