#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Отобрать файлы GNSS из локальной копии vendor A для Waydroid ARM64."""
import sys
from pathlib import Path
import re,subprocess
r=Path('vendor')
avail={Path(f).name for f in Path('wd-libs.txt').read_text().splitlines() if not f.startswith('system/')}
avail.update('libm.so libc.so libdl.so liblog.so libnativewindow.so libbinder_ndk.so libz.so libsync.so libvndksupport.so libutils.so libc++.so libbase.so'.split())
libs=set(); todo=[r/'bin/mnld',r/'bin/hw/android.hardware.gnss-service.mediatek']
# hw_get_module и HIDL загружают эти библиотеки динамически, вне DT_NEEDED.
for plugin in ('gps.default.so', 'android.hardware.gnss@2.1-impl-mediatek.so'):
 todo.append(r/'lib64/hw'/plugin)
 libs.add(plugin)
for f in todo:
 for name in re.findall(r'NEEDED.*?\[(.*?)\]',subprocess.check_output(['readelf','-d',f],text=True)):
  if name in avail or name in libs:continue
  path=next((f for f in (r/'lib64'/name,r/'lib64/hw'/name) if f.is_file()),None)
  if not path:raise ValueError(name)
  todo.append(path);libs.add(name)
import shutil
import hashlib
assert len(todo)==21
base=Path("wd-stage")
base.mkdir(exist_ok=False)
files=todo+[r/"etc/vintf/manifest/gnss-mtk.xml",r/"etc/vintf/manifest/gnss@2.1-service.xml"]
for f in files:
 assert f.is_file() and not f.is_symlink() and str(f) not in Path('wd-libs.txt').read_text().splitlines()
 dst=base/f
 dst.parent.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(f,dst)
 dst.chmod(0o755 if 'bin' in f.parts else 0o644)
private=base/'vendor/lib64/fleur-gnss'
private.mkdir()
shutil.copyfile(r/'lib64/libc++.so',private/'libc++.so')
(private/'libc++.so').chmod(0o644)
service=base/'vendor/etc/init/fleur-gnss.rc'
service.parent.mkdir(exist_ok=True)
service.write_bytes(Path(sys.argv[1],'fleur-gnss.rc').read_bytes())
service.chmod(0o644)
for d in base.rglob('*'):
 if d.is_dir():d.chmod(0o755)
print('GNSS vendor files',len(files)+2)

