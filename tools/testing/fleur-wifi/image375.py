"""Упаковка ядра с пассивным снимком и отчёта MIEL375 поверх v373."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[373], "v373")
_, ram, dt = unpack(source)
kernel = Path(sys.argv[2]).read_bytes()
require(b"miel_boot_wdt\0" in gzip.decompress(kernel), "watchdog")
files, trailer = entries(gzip.decompress(ram))
meta, report = files["report345"]
marker = b"sum=$(printf "
require(report.count(marker) == report.count(b"MIEL351 ") == 1, "report")
report = report.replace(b"MIEL351 ", b"MIEL375 ").replace(
    marker, Path(__file__).with_name("fields375").read_bytes() + marker)
subprocess.run(["dash", "-n"], input=report, check=True)
meta[6] = len(report)
files["report345"] = meta, report
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
blob = pack(source, kernel, ram, dt)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = "boot-b-v375-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V375_IMAGE_OK", len(blob), sha256(blob).hexdigest(), sha256(kernel).hexdigest())
