"""Встраиваем conn402 и ROM-патчи 2_1 в образ v402."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

FIRMWARE = {
    "soc2_2_ram_mcu_2_1_hdr.bin":
        (198764, "ceb461dfc412e1b31d9c64186ee70c1d3ff5c8f5eac6b5fc1d112a607092064b"),
    "soc2_2_ram_wifi_2_1_hdr.bin":
        (243344, "bc642136fd0a9c6ded0653225955cb3485821ff9014f029db859882e7f1e5819"),
    "WIFI_RAM_CODE_soc2_2_2_1.bin":
        (691064, "6a8e9b2f8d52f04d71a0e0afe26ea0055d99a0aea64022ec76c01e1e9e52de3a"),
}

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[401], "v401")
kernel, ram, dt = unpack(source)
files, trailer = entries(gzip.decompress(ram))
for key in ("init", "report345", "miel-usb-clocks.ko", "conn401.ko",
            "miel-pwrap.ko", "vcn390.ko", "prov391.ko",
            "miel-consys-preflight.ko", "miel-spm-diag.ko",
            "miel-wifi-resources.ko", "miel-sspm-link.ko",
            "miel-sspm-ctrl.ko", "lib/firmware/regulatory.db"):
    require(key in files, key)
if "conn402.ko" in files:
    raise ValueError("conn402.ko")

module = Path(sys.argv[2]).read_bytes()
require(module[:4] == b"\x7fELF", "conn402")
meta = files["conn401.ko"][0].copy()
meta[0] = max(m[0] for m, _ in files.values()) + 1
meta[6], meta[11] = len(module), len("conn402.ko") + 1
files["conn402.ko"] = meta, module
files.pop("conn401.ko")
init = files["init"][1]
old = b'    insmod /conn401.ko || echo "MIEL401 CONN UNAVAILABLE" >/dev/console\n'
new = b'    insmod /conn402.ko || echo "MIEL402 CONN UNAVAILABLE" >/dev/console\n'
require(init.count(old) == 1, "init")
init = init.replace(old, new)
meta = files["init"][0].copy()
meta[6] = len(init)
files["init"] = meta, init
report = files["report345"][1]
old_fields = Path(__file__).with_name("fields401").read_bytes()
new_fields = Path(__file__).with_name("fields402").read_bytes()
require(report.count(old_fields) == 1 and report.count(b"MIEL401 ") == 1, "report")
report = report.replace(old_fields, new_fields).replace(b"MIEL401 ", b"MIEL402 ")
meta = files["report345"][0].copy()
meta[6] = len(report)
files["report345"] = meta, report
fwdir = Path(sys.argv[3])
base_meta = files["lib/firmware/regulatory.db"][0].copy()
next_ino = max(m[0] for m, _ in files.values()) + 1
for name, (size, digest) in FIRMWARE.items():
    key = "lib/firmware/" + name
    require(key not in files, key)
    data = (fwdir / name).read_bytes()
    require(len(data) == size and sha256(data).hexdigest() == digest, name)
    meta = base_meta.copy()
    meta[0] = next_ino
    next_ino += 1
    meta[6], meta[11] = len(data), len(key) + 1
    files[key] = meta, data
for name in ("init", "report345"):
    subprocess.run(["dash", "-n"], input=files[name][1], check=True)
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
blob = pack(source, kernel, ram, dt)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = "boot-b-v402-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V402_IMAGE_OK", len(blob), sha256(blob).hexdigest())
