"""Встраиваем замер ACK при включённом домене в закреплённый образ v384."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[384], "v384")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
for key in ("init", "report345", "miel-usb-clocks.ko", "conn384.ko"):
    require(key in files, key)
module = Path(sys.argv[2]).read_bytes()
files.pop("conn384.ko", None)
key = "conn385.ko"
meta = files["miel-usb-clocks.ko"][0].copy()
meta[0] = max(m[0] for m, _ in files.values()) + 1
meta[6], meta[11] = len(module), len(key) + 1
files[key] = meta, module
init = files["init"][1]
old = b'    insmod /conn384.ko || echo "MIEL384 UNAVAILABLE" >/dev/console\n'
require(init.count(old) == 1, "init")
init = init.replace(old, b'    insmod /conn385.ko || echo "MIEL385 UNAVAILABLE" >/dev/console\n')
meta = files["init"][0].copy()
meta[6] = len(init)
files["init"] = meta, init
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields384").read_bytes()
new_fields = Path(__file__).with_name("fields385").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL384 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL384 ", b"MIEL385 ")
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
name = "boot-b-v385-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V385_IMAGE_OK", len(blob), sha256(blob).hexdigest())
