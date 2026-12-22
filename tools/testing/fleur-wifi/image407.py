"""Упаковка v407–410 из проверенного v406. Модель формирует только CPIO."""
from hashlib import sha256
import gzip
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

lab = Path(__file__).resolve().parent
source, modules, stage, tools = map(Path, sys.argv[1:5])
mode = sys.argv[5]
version = int(sys.argv[6]) if len(sys.argv) == 7 else 407
require(version in (407, 408, 409, 410) and len(sys.argv) in (6, 7), "version")
require(mode in ("guest", "native"), "mode")
blob = source.read_bytes()
require(sha256(blob).hexdigest() == PINS[406], "v406")
kernel, ram, dt = unpack(blob)
files, trailer = entries(gzip.decompress(ram))
original = set(files)
inodes = max(m[0] for m, _ in files.values())


def put(name, data, perm=0o600):
    global inodes
    require(len(data) > 0 and not name.startswith("/") and ".." not in name, name)
    meta = files.get(name, files["conn405.ko"])[0].copy()
    if name not in original:
        inodes += 1
        meta[0], meta[1], meta[11] = inodes, 0o100000 | perm, len(name) + 1
    meta[6] = len(data)
    files[name] = meta, data


def script(name, data):
    subprocess.run(["dash", "-n"], input=data, check=True)
    put(name, data, 0o700)


sums = (stage / "SHA256SUMS").read_bytes()
require(sha256(sums).hexdigest() == "75544e72035ace8c481ed806d1a055a44c02328a594b2b01e6c25ee504df151c",
        "stage manifest")
for line in sums.decode().splitlines():
    digest, name = line.split()
    if name in ("wlan_drv_gen4m.ko", "miel-emi.ko"):
        continue
    if version >= 408 and name == "wmt_drv.ko":
        continue
    data = (stage / name).read_bytes()
    require(sha256(data).hexdigest() == digest, name)
    dest = name if name.endswith(".ko") else "lib/firmware/" + name
    if dest in original:
        require(files[dest][1] == data, dest)
    else:
        put(dest, data, 0o644)
for name, digest in (
    ("sbin/iw", "d80e475972e85fae1264fcfcc60aa46ad84779162a1359effe8929586b46ed6b"),
    ("lib/aarch64-linux-gnu/libnl-3.so.200", "097574c735337773b321f2870ab526a445d94ff5d7e48c107d732151ff70535d"),
    ("lib/aarch64-linux-gnu/libnl-genl-3.so.200", "b2698411164da196ed34df3aab75dab1713de491b7ac740052063ee8a6bb2505"),
):
    data = (tools / name).read_bytes()
    require(sha256(data).hexdigest() == digest, name)
    put("usr/" + name if name.startswith("sbin") else name, data, 0o755)
paths = ["wmt/miel-wmt-memory.ko", "emi/miel-emi.ko", "wlan_drv_gen4m.ko", "conn/conn405.ko"]
if version >= 408:
    paths.append("wmt_drv.ko")
for path in paths:
    module = (modules / path).read_bytes()
    require(module.startswith(b"\x7fELF") and b"vermagic=6.16.4-fleur " in module, path)
    put(Path(path).name, module)
for name, tag in (("wlan_drv_gen4m.ko", b"MIEL407 MODEL"), ("miel-emi.ko", b"fault407"),
                  ("conn405.ko", b"scenario")):
    require((tag in files[name][1]) == (mode == "guest"), name + " variant")
init = files["init"][1]
anchor = b'    insmod /conn405.ko || echo "MIEL405 CONN UNAVAILABLE" >/dev/console'
require(init.count(anchor) == 1, "launch")
script("init", init.replace(anchor, b'    /start407 || echo "MIEL407 START FAILED" >/dev/console'))
report = files["report345"][1]
require(report.count(b"MIEL406 ") == report.count(b"sum=$(printf ") == 1, "report")
fields = (lab / "fields407").read_bytes()
if version >= 408:
    fields += b"\n" + (lab / "fields408").read_bytes()
    for name, mark in (("wmt_drv", b"miel_wmt_accept408"), ("miel-emi", b"smc408"),
                       ("wlan_drv_gen4m", b"miel_wmt_wifi408"), ("conn405", b"miel_wmt_accept408")):
        require(mark in files[name + ".ko"][1], name)
if version >= 409:
    fields += b"\n" + (lab / "fields409").read_bytes()
    driver = files["wlan_drv_gen4m.ko"][1]
    require(b"probe409" in driver and (b"fail409" in driver) == (mode == "guest"), "probe409")
if version == 410:
    name = "soc2_2_ram_bt_2_1_hdr.bin"
    data = (stage / name).read_bytes()
    require(sha256(data).hexdigest() == "089e40cdc7fcb78408f056976b3179e9b617640575faa175014dc2eb93be7b6f",
            name)
    put("lib/firmware/" + name, data, 0o644)
    fields += b"\n" + (lab / "fields410").read_bytes()
    conn = files["conn405.ko"][1]
    require(b"stp410" in conn and (b"fault410" in conn) == (mode == "guest"), "stp410")
    require((b"miel-btif410" in conn) == (mode == "native"), "btif410")
report = report.replace(b"MIEL406 ", f"MIEL{version} ".encode()).replace(
    b"sum=$(printf ", fields + b"\nsum=$(printf ")
script("report345", report)
script("start407", (lab / "start407").read_bytes())
raw = b"".join(record(name, *entry) for name, entry in files.items())
raw += record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=6)
require(entries(gzip.decompress(ram)) == (files, trailer), "ramdisk")
Path("Image").write_bytes(gzip.decompress(kernel))
Path(f"ram{version}.gz").write_bytes(ram)
if mode == "native":
    image = pack(blob, kernel, ram, dt)
    layout(image)
    require(unpack(image) == [kernel, ram, dt], "components")
    name = f"boot-b-v{version}-wifi.img"
    Path(name).write_bytes(image)
    Path("SHA256SUMS").write_text(f"{sha256(image).hexdigest()}  {name}\n", encoding="ascii")
    print(f"V{version}_IMAGE_OK", len(image), sha256(image).hexdigest())
else:
    print(f"V{version}_GUEST_CPIO_OK", len(ram))
