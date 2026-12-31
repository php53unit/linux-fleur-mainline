"""Встраиваем снятие защиты шин на активном домене в образ v395."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[395], "v395")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
for key in ("init", "report345", "miel-usb-clocks.ko", "conn395.ko",
            "miel-pwrap.ko", "vcn390.ko", "prov391.ko",
            "miel-consys-preflight.ko", "miel-spm-diag.ko",
            "miel-wifi-resources.ko", "miel-sspm-link.ko",
            "miel-sspm-ctrl.ko"):
    require(key in files, key)
if "conn396.ko" in files:
    raise ValueError("conn396.ko")


module = Path(sys.argv[2]).read_bytes()
require(module[:4] == b"\x7fELF", "conn396")
meta = files["conn395.ko"][0].copy()
meta[0] = max(m[0] for m, _ in files.values()) + 1
meta[6], meta[11] = len(module), len("conn396.ko") + 1
files["conn396.ko"] = meta, module
files.pop("conn395.ko")
init = files["init"][1]
old = b'    insmod /conn395.ko || echo "MIEL395 CONN UNAVAILABLE" >/dev/console\n'
new = b'    insmod /conn396.ko || echo "MIEL396 CONN UNAVAILABLE" >/dev/console\n'
require(init.count(old) == 1, "init")
init = init.replace(old, new)
meta = files["init"][0].copy()
meta[6] = len(init)
files["init"] = meta, init
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields395").read_bytes()
new_fields = Path(__file__).with_name("fields396").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL395 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL395 ", b"MIEL396 ")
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
name = "boot-b-v396-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V396_IMAGE_OK", len(blob), sha256(blob).hexdigest())
