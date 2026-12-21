"""Встраиваем обновлённый miel-pwrap и conn401 в образ v401."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[400], "v400")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
for key in ("init", "report345", "miel-usb-clocks.ko", "conn400.ko",
            "miel-pwrap.ko", "vcn390.ko", "prov391.ko",
            "miel-consys-preflight.ko", "miel-spm-diag.ko",
            "miel-wifi-resources.ko", "miel-sspm-link.ko",
            "miel-sspm-ctrl.ko"):
    require(key in files, key)
if "conn401.ko" in files:
    raise ValueError("conn401.ko")

pwrap = Path(sys.argv[3]).read_bytes()
require(pwrap[:4] == b"\x7fELF", "miel-pwrap")
meta = files["miel-pwrap.ko"][0].copy()
meta[6] = len(pwrap)
files["miel-pwrap.ko"] = meta, pwrap

module = Path(sys.argv[2]).read_bytes()
require(module[:4] == b"\x7fELF", "conn401")
meta = files["conn400.ko"][0].copy()
meta[0] = max(m[0] for m, _ in files.values()) + 1
meta[6], meta[11] = len(module), len("conn401.ko") + 1
files["conn401.ko"] = meta, module
files.pop("conn400.ko")
init = files["init"][1]
old = b'    insmod /conn400.ko || echo "MIEL400 CONN UNAVAILABLE" >/dev/console\n'
new = b'    insmod /conn401.ko || echo "MIEL401 CONN UNAVAILABLE" >/dev/console\n'
require(init.count(old) == 1, "init")
init = init.replace(old, new)
meta = files["init"][0].copy()
meta[6] = len(init)
files["init"] = meta, init
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields400").read_bytes()
new_fields = Path(__file__).with_name("fields401").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL400 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL400 ", b"MIEL401 ")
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
name = "boot-b-v401-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V401_IMAGE_OK", len(blob), sha256(blob).hexdigest())
