"""Заменяем SSPM-заглушку реальными модулями SSPM в образе v391."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[391], "v391")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
for key in ("init", "report345", "miel-usb-clocks.ko", "vcn390.ko",
            "prov391.ko", "miel-consys-preflight.ko", "miel-spm-diag.ko",
            "miel-wifi-resources.ko", "miel-sspm-link.ko",
            "miel-sspm-ctrl.ko", "sspm391.ko"):
    require(key in files, key)
files.pop("sspm391.ko", None)
init = files["init"][1]
old = (b'    insmod /vcn390.ko || echo "MIEL390 UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-consys-preflight.ko || echo "MIEL-CONSYS-PREFLIGHT UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-spm-diag.ko || echo "MIEL-SPM-DIAG UNAVAILABLE" >/dev/console\n'
       b'    insmod /sspm391.ko || echo "MIEL391-SSPM-STUB UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-wifi-resources.ko || echo "MIEL-WIFI-RESOURCES UNAVAILABLE" >/dev/console\n'
       b'    insmod /prov391.ko || echo "MIEL391 UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-charger.ko || echo "MIEL-CHARGER UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-adc.ko || ok=0\n'
       b'    insmod /miel-lvts.ko || ok=0\n'
       b'    insmod /miel-freq.ko || ok=0\n'
       b'    if [ "$ok" != 1 ]; then\n'
       b'        echo "MIEL-THERM DEGRADED" >/dev/console\n'
       b'        for n in 7 6; do\n'
       b'            f=/sys/devices/system/cpu/cpu$n/online\n'
       b'            if [ "$(cat "$f")" = 1 ]; then echo 0 >"$f" || echo "CPU$n STILL_ON"; fi\n'
       b'        done\n'
       b'    fi\n')
new = (b'    insmod /vcn390.ko || echo "MIEL390 UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-consys-preflight.ko || echo "MIEL-CONSYS-PREFLIGHT UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-spm-diag.ko || echo "MIEL-SPM-DIAG UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-charger.ko || echo "MIEL-CHARGER UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-adc.ko || ok=0\n'
       b'    insmod /miel-lvts.ko || ok=0\n'
       b'    insmod /miel-freq.ko || ok=0\n'
       b'    if [ "$ok" != 1 ]; then\n'
       b'        echo "MIEL-THERM DEGRADED" >/dev/console\n'
       b'        for n in 7 6; do\n'
       b'            f=/sys/devices/system/cpu/cpu$n/online\n'
       b'            if [ "$(cat "$f")" = 1 ]; then echo 0 >"$f" || echo "CPU$n STILL_ON"; fi\n'
       b'        done\n'
       b'    fi\n'
       b'    insmod /miel-sspm-link.ko || echo "MIEL-SSPM-LINK UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-sspm-ctrl.ko || echo "MIEL-SSPM-CTRL UNAVAILABLE" >/dev/console\n'
       b'    insmod /miel-wifi-resources.ko || echo "MIEL-WIFI-RESOURCES UNAVAILABLE" >/dev/console\n'
       b'    insmod /prov391.ko || echo "MIEL391 UNAVAILABLE" >/dev/console\n')
require(init.count(old) == 1, "init")
init = init.replace(old, new)
meta = files["init"][0].copy()
meta[6] = len(init)
files["init"] = meta, init
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields391").read_bytes()
new_fields = Path(__file__).with_name("fields392").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL391 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL391 ", b"MIEL392 ")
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
name = "boot-b-v392-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V392_IMAGE_OK", len(blob), sha256(blob).hexdigest())
