"""Встраиваем изолированный цикл домена CONN в закреплённый образ v383."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[383], "v383")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
for key in ("init", "report345", "miel-usb-clocks.ko", "miel-consys-preflight.ko",
            "miel-spm-diag.ko", "passive383.ko"):
    require(key in files, key)
module = Path(sys.argv[2]).read_bytes()
key = "conn384.ko"
meta = files["miel-usb-clocks.ko"][0].copy()
meta[0] = max(m[0] for m, _ in files.values()) + 1
meta[6], meta[11] = len(module), len(key) + 1
files[key] = meta, module
for old in ("miel-consys-preflight.ko", "miel-spm-diag.ko", "passive383.ko"):
    files.pop(old, None)
init = files["init"][1]
old = (b'    if insmod /miel-consys-preflight.ko && insmod /miel-spm-diag.ko; then\n'
       b'        insmod /passive383.ko || echo "MIEL383 UNAVAILABLE" >/dev/console\n'
       b'    fi\n')
require(init.count(old) == 1, "init")
init = init.replace(old, b'    insmod /conn384.ko || echo "MIEL384 UNAVAILABLE" >/dev/console\n')
meta = files["init"][0].copy()
meta[6] = len(init)
files["init"] = meta, init
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields383").read_bytes()
new_fields = Path(__file__).with_name("fields384").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL383 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL383 ", b"MIEL384 ")
meta = files["report345"][0].copy()
meta[6] = len(report)
files["report345"] = meta, report
for name in ("init", "report345"):
    subprocess.run(["dash", "-n"], input=files[name][1], check=True)
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
blob = pack(source, kernel, ram, dt)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = "boot-b-v384-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V384_IMAGE_OK", len(blob), sha256(blob).hexdigest())
