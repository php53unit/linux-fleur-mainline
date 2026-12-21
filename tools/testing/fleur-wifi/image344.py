"""Собираем boot v2 из локального v65 с сохранением остальных записей newc."""
import gzip
from hashlib import sha256, sha1
from pathlib import Path
import struct
import subprocess
import sys

from boot352 import align, entries, unpack

version = sys.argv[3] if len(sys.argv) == 4 else "344"
if version not in ("344", "345", "346", "347", "348", "351"):
    raise ValueError("version")
base, build = map(Path, sys.argv[1:3])
original = base.read_bytes()
if sha256(original).hexdigest() != "22a1fd08681745e631426f8e9efe0edb9058e342f975370137afb84de0af7e26":
    raise SystemExit("unexpected v65 boot image")


def record(name, fields, data):
    meta = fields.copy()
    meta[6] = len(data)
    meta[11] = len(name) + 1
    head = b"070701" + b"".join(f"{v:08X}".encode() for v in meta) + name.encode() + b"\0"
    return head.ljust(align(len(head), 4), b"\0") + data.ljust(align(len(data), 4), b"\0")


kernel, ramdisk, dtb = unpack(original)
items, trailer = entries(gzip.decompress(ramdisk))
old = items.copy()
anchor = b'    insmod /miel-wmt-memory.ko || echo "MIEL-WMT RESERVES_UNAVAILABLE" >/dev/console'
init = items["init"][1]
if init.count(anchor) != 1 or init.index(b"androidboot.slot_suffix=_b") > init.index(anchor):
    raise SystemExit("slot guard mismatch")
# Диагностика идёт внутри существующей ветки B. Отказ не прерывает загрузку.
init = init.replace(anchor, b'''    if insmod /miel-wmt-memory.ko; then
        /diag344 || echo "MIEL344 DIAG_UNAVAILABLE" >/dev/console
    else
        echo "MIEL-WMT RESERVES_UNAVAILABLE" >/dev/console
    fi''')
subprocess.run(["dash", "-n"], input=init, check=True)
payloads = {
    "init": init,
    "miel-wmt-memory.ko": (build / "wmt342/miel-wmt-memory.ko").read_bytes(),
    "miel-preflight343.ko": (build / "native343/miel-preflight343.ko").read_bytes(),
    "once344": Path("once344").read_bytes(),
    "diag344": Path("diag344").read_bytes(),
}
if version in ("345", "346", "347", "348", "351"):
    from usb345 import prepare
    prepare(payloads, items, version)
if version == "348":
    payloads["miel-gps348.ko"] = Path("gps348/miel-gps348.ko").read_bytes()
if version == "351":
    del payloads["miel-preflight343.ko"]
    payloads["miel-observe351.ko"] = (build / "native351/miel-observe351.ko").read_bytes()
ino = max(f[0] for f, _ in items.values())
for name, data in payloads.items():
    if name in ("init", "miel-wmt-memory.ko", "usb-diag"):
        fields = items[name][0].copy()
    else:
        if name in items:
            raise ValueError("name collision")
        ino += 1
        fields = items["init"][0].copy()
        fields[0], fields[1], fields[4] = ino, 0o100600 if name.endswith(".ko") else 0o100700, 1
    fields[6] = len(data)
    fields[11] = len(name) + 1
    items[name] = (fields, data)
raw = b"".join(record(k, *v) for k, v in items.items()) + record("TRAILER!!!", trailer, b"")
newram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), compresslevel=9, mtime=0)
if len(raw) >= 64 << 20:
    raise ValueError("ramdisk budget")
# В boot v2 идентификатор включает размеры пустых second и recovery_dtbo.
def pack(ram):
    header = bytearray(original[:2048])
    struct.pack_into("<I", header, 16, len(ram))
    digest = sha1()
    for data in (kernel, ram, b"", b"", dtb):
        digest.update(data)
        digest.update(struct.pack("<I", len(data)))
    header[576:596] = digest.digest()
    return bytes(header) + b"".join(data.ljust(align(len(data), 2048), bytes(1))
                                   for data in (kernel, ram, dtb))


if pack(ramdisk) != original:
    raise ValueError("v65 roundtrip")
image = Path(f"boot-b-v{version}-wifi.img")
image.write_bytes(pack(newram))
blob = image.read_bytes()
k, r, d = unpack(blob)
if (k, r, d) != (kernel, newram, dtb):
    raise ValueError("boot component mismatch")
actual, _ = entries(gzip.decompress(r))
if actual != items or {n for n in actual if old.get(n) != actual[n]} != set(payloads):
    raise ValueError("unexpected initramfs change")
Path("Image344").write_bytes(gzip.decompress(k))
Path("ram344.gz").write_bytes(r)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {image}\n", encoding="ascii")
print(f"V{version}_IMAGE bytes={len(blob)} entries={len(items)} changed={len(payloads)} kernel=original dtb=original")
