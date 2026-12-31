"""Встраиваем полные слова v383 в проверенную ветку B образа v381."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[381], "v381")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
for key in ("miel-consys-preflight.ko", "miel-spm-diag.ko", "init", "report345"):
    require(key in files, key)


def replace(key, data):
    meta = files[key][0].copy()
    meta[6] = len(data)
    files[key] = meta, data


replace("miel-consys-preflight.ko", Path(sys.argv[2]).read_bytes())
replace("miel-spm-diag.ko", Path(sys.argv[3]).read_bytes())
passive = Path(sys.argv[4]).read_bytes()
key = "passive383.ko"
meta = files["miel-spm-diag.ko"][0].copy()
meta[0] = max(m[0] for m, _ in files.values()) + 1
meta[6], meta[11] = len(passive), len(key) + 1
files[key] = meta, passive
files.pop("passive381.ko", None)
init = files["init"][1]
old = b'insmod /passive381.ko || echo "MIEL381 UNAVAILABLE" >/dev/console'
require(init.count(old) == 1, "init")
replace("init", init.replace(old, b'insmod /passive383.ko || echo "MIEL383 UNAVAILABLE" >/dev/console'))
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields381").read_bytes()
new_fields = Path(__file__).with_name("fields383").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL381 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL381 ", b"MIEL383 ")
replace("report345", report)
for name in ("init", "report345"):
    subprocess.run(["dash", "-n"], input=files[name][1], check=True)
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
blob = pack(source, kernel, ram, dt)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = "boot-b-v383-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V383_IMAGE_OK", len(blob), sha256(blob).hexdigest())
