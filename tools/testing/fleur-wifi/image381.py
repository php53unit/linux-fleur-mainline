"""Встраиваем пассивный опрос в уже проверенную ветку B образа v378."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[378], "v378")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
module = Path(sys.argv[2]).read_bytes()
require(b"miel_scpsys_snapshot\0" in module and b"reset_control_status\0" in module
        and b"miel_consys_preflight_v2\0" not in module, "native")
key = "passive381.ko"
meta = files["miel-spm-diag.ko"][0].copy()
meta[0] = max(m[0] for m, _ in files.values()) + 1
meta[6], meta[11] = len(module), len(key) + 1
files[key] = meta, module
init = files["init"][1]
marker = b'    insmod /miel-charger.ko'
require(init.count(marker) == 1, "init")
init = init.replace(marker, b'''    if insmod /miel-consys-preflight.ko && insmod /miel-spm-diag.ko; then
        insmod /passive381.ko || echo "MIEL381 UNAVAILABLE" >/dev/console
    fi
''' + marker)
report = files["report345"][1]
marker = b"sum=$(printf "
require(report.count(marker) == report.count(b"MIEL378 ") == 1, "report")
report = report.replace(b"MIEL378 ", b"MIEL381 ").replace(
    marker, Path(__file__).with_name("fields381").read_bytes() + marker)
for name, data in (("init", init), ("report345", report)):
    subprocess.run(["dash", "-n"], input=data, check=True)
    meta = files[name][0]
    meta[6] = len(data)
    files[name] = meta, data
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
blob = pack(source, kernel, ram, dt)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = "boot-b-v381-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V381_IMAGE_OK", len(blob), sha256(blob).hexdigest())
