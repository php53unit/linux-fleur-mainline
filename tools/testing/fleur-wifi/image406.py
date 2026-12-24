"""Добавляет диагностический канал axidbg к образу v405."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source, module = (Path(name).read_bytes() for name in sys.argv[1:])
require(sha256(source).hexdigest() == PINS[405], "v405")
require(module.startswith(b"\x7fELF") and b"axi_debug\0" in module, "conn405 axi_debug")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
report = files["report345"][1]
require(report.count(b"MIEL405 ") == 1, "report protocol")
anchor = b"sum=$(printf "
require(report.count(anchor) == 1, "report digest")
fields = Path(__file__).with_name("fields-axi406").read_bytes()
report = report.replace(b"MIEL405 ", b"MIEL406 ").replace(
    anchor, fields + b'body="$body $(axi_field /sys/module/conn405/parameters/axi_debug)"\n' + anchor)
report = report.replace(b"|mcu-fault|", b"|mcu-fault|wlan-handoff-fail|wlan-drain-fail|")
subprocess.run(["dash", "-n"], input=report, check=True)
for name, data in (("conn405.ko", module), ("report345", report)):
    meta = files[name][0].copy()
    meta[6] = len(data)
    files[name] = meta, data
raw = b"".join(record(name, *entry) for name, entry in files.items())
raw += record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
image = pack(source, kernel, ram, dt)
layout(image)
require(unpack(image) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = "boot-b-v406-wifi.img"
Path(name).write_bytes(image)
digest = sha256(image).hexdigest()
Path("SHA256SUMS").write_text(f"{digest}  {name}\n", encoding="ascii")
print("V406_IMAGE_OK", len(image), digest)
