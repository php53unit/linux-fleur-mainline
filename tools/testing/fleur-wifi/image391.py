"""Встраиваем preflight привязки поставщика VCN18 в образ v390."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[390], "v390")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
require("vcn390.ko" in files, "vcn390.ko")
extras = (
    ("prov391.ko", Path(sys.argv[2]).read_bytes()),
    ("miel-consys-preflight.ko", Path(sys.argv[3]).read_bytes()),
    ("miel-spm-diag.ko", Path(sys.argv[4]).read_bytes()),
    ("miel-wifi-resources.ko", Path(sys.argv[5]).read_bytes()),
    ("sspm391.ko", Path(sys.argv[6]).read_bytes()),
)
for key in ("init", "report345", "miel-usb-clocks.ko"):
    require(key in files, key)
next_ino = max(m[0] for m, _ in files.values()) + 1
for key, module in extras:
    meta = files["miel-usb-clocks.ko"][0].copy()
    meta[0] = next_ino
    next_ino += 1
    meta[6], meta[11] = len(module), len(key) + 1
    files[key] = meta, module
init = files["init"][1]
old = b'    insmod /vcn390.ko || echo "MIEL390 UNAVAILABLE" >/dev/console\n'
added = old + (
    b'    insmod /miel-consys-preflight.ko || echo "MIEL-CONSYS-PREFLIGHT UNAVAILABLE" >/dev/console\n'
    b'    insmod /miel-spm-diag.ko || echo "MIEL-SPM-DIAG UNAVAILABLE" >/dev/console\n'
    b'    insmod /sspm391.ko || echo "MIEL391-SSPM-STUB UNAVAILABLE" >/dev/console\n'
    b'    insmod /miel-wifi-resources.ko || echo "MIEL-WIFI-RESOURCES UNAVAILABLE" >/dev/console\n'
    b'    insmod /prov391.ko || echo "MIEL391 UNAVAILABLE" >/dev/console\n'
)
require(init.count(old) == 1, "init")
init = init.replace(old, added)
meta = files["init"][0].copy()
meta[6] = len(init)
files["init"] = meta, init
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields390").read_bytes()
new_fields = Path(__file__).with_name("fields391").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL390 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL390 ", b"MIEL391 ")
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
name = "boot-b-v391-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V391_IMAGE_OK", len(blob), sha256(blob).hexdigest())
