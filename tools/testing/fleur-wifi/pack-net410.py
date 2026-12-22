"""Дополняет проверенный образ Wi-Fi компонентами одноразовой проверки сети."""
from hashlib import sha256
import gzip
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require

src, root, dest = map(Path, sys.argv[1:])
blob = src.read_bytes()
require(sha256(blob).hexdigest() ==
        "30f078236bb5381e2d786be9d342ebd681b52b38c714446ecd35631823ed0848", "v410")
kernel, compressed, dt = unpack(blob)
files, trailer = entries(gzip.decompress(compressed))
inode = max(meta[0] for meta, _ in files.values())
lab = Path(__file__).resolve().parent

def put(name, data, mode):
    global inode
    inode += 1
    meta = files["start407"][0].copy()
    meta[0], meta[1], meta[4], meta[6], meta[11] = inode, mode, 1, len(data), len(name) + 1
    files[name] = (meta, data)

for line in (root / "SHA256SUMS").read_text().splitlines():
    digest, name = line.split()
    require(name.startswith(("usr/", "lib/", "etc/")) and ".." not in name, name)
    data = (root / name).read_bytes()
    require(sha256(data).hexdigest() == digest, name)
    put(name, data, 0o100755 if name.startswith(("usr/sbin/", "usr/bin/")) else 0o100644)
for name in ("net410", "dhcp410"):
    data = (lab / name).read_bytes()
    subprocess.run(["dash", "-n"], input=data, check=True)
    put(name, data, 0o100700)
put("wpa-trace410.awk", (lab / "wpa-trace410.awk").read_bytes(), 0o100644)
put("etc/resolv.conf", b"/run/resolv410", 0o120777)

name = "usb-diag"
usb = files[name][1]
needle = b'            busybox cat /run/frame345 >&3 || break\n'
require(usb.count(needle) == 1, name)
usb = usb.replace(needle, needle + b'''            if [ ! -e /run/net410-attempt ] &&
               grep -q ' owner=wlan0:0:1 scan=' /run/frame345; then
                sh /net410 <&3 >&3 || :
            fi
''')
put(name, usb, 0o100700)
raw = b"".join(record(name, *entry) for name, entry in files.items())
raw += record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=6)
require(entries(gzip.decompress(ram)) == (files, trailer), "ramdisk")
out = pack(blob, kernel, ram, dt)
layout(out)
require(unpack(out) == [kernel, ram, dt], "components")
dest.mkdir(parents=True, exist_ok=True)
name = "boot-b-v410-wifi.img"
(dest / name).write_bytes(out)
(dest / "ram410.gz").write_bytes(ram)
(dest / "Image").write_bytes(gzip.decompress(kernel))
(dest / "SHA256SUMS").write_text(f"{sha256(out).hexdigest()}  {name}\n", encoding="ascii")
