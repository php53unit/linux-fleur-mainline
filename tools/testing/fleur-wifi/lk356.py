"""Статическая сверка полей boot v2 и мест формирования параметров LK."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import subprocess
import sys

from boot352 import unpack
from lk355 import inspect_lk, layout, require
from ready352 import PIN

lk, image = (Path(arg).read_bytes() for arg in sys.argv[1:])
inspect_lk(lk)
require(sha256(image).hexdigest() == PIN, "v351")
offset = layout(image)
for pc, code in {
    0x2c67a: "3846002623f09bf9",
    0x4f9b8: "f0b5adf2a46ddff824547746dff820047d44784400f04cff",
    0x50868: "08b5fff70fff00b1c06808bd",
    0x4fbb0: "4af61e356358cdf2b775", 0x4fbd4: "a84200f09f80",
    0x4fd32: "01eb43112031d162", 0x64966: "fff787fd",
    0x2c6d4: "84f83f62", 0x2c840: "04f1400923f0d6fc",
    0x2c874: "484600f06bfc", 0x2d17e: "02f50062",
    0x2c932: "00f007fc0646", 0x2c93e: "2846656939463246009525690195fcf752f9",
    0x4f9f6: "a36a", 0x4fa04: "dfe813f012000a00050020013a01f74bd4f87026",
    0x64544: "039b3046c8215a1c0092664a7a44daf7dbfa00283cdd3046c8f7f8fd",
}.items():
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))

# Парсер получает указатели по именам, совпадение с адресом загрузки не доказано.
for literal, pc, name in ((0x4fde8, 0x4f9ce, b"boot"), (0x4fde4, 0x4f9cc, b"vendor_boot")):
    require(lk.startswith(name + b"\0", pc + unpack_from("<I", lk, literal)[0]), "lookup")
fmt = 0x64554 + unpack_from("<I", lk, 0x646e8)[0]
require(lk.startswith(b"androidboot.slot_suffix=%s androidboot.slot=%s\0", fmt), "slot format")
cmd = image[64:575].split(b"\0", 1)[0]
require(cmd and not any(image[575:576] + image[608:1632]), "extra_cmdline")
Path("cmd356").write_bytes(cmd)
_, _, dt = unpack(image)
magic, total, header, size, count, start, page, version = unpack_from(">8I", dt)
require((magic, total, header, size, count, start, page, version) ==
        (0xd7b7ab1e, len(dt), 32, 32, 1, 32, 2048, 0), "DT table")
length, at = unpack_from(">II", dt, start)
require(at == header + count * size == 64 and at + length == total, "DTB bounds")
tree = dt[at:]
require(unpack_from(">II", tree) == (0xd00dfeed, length), "FDT")
Path("miel356.dtb").write_bytes(tree)
for prop, expected in (("xiaomi,miel-v9-root", "msdc1"), ("xiaomi,miel-v16", "msdc1-lvts")):
    require(subprocess.check_output(["fdtget", "miel356.dtb", "/chosen", prop],
                                    text=True).strip() == expected, prop)
print(f"V356_LK dtb_offset={offset + at} cmdline={len(cmd)} slot_format=present slot_path=unproven")
