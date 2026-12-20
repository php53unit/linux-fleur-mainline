"""Адреса LastBus в Image и импорты модулей из vendor."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys

if len(sys.argv) != 3:
    raise SystemExit("python3 stock164.py boot.img vendor_modules_dir")
modules = Path(sys.argv.pop())
from stock129 import kernel

digests = {
    "wlan_drv_gen4m.ko": "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749",
    "wmt_chrdev_wifi.ko": "251dff6b98a8c774bf99d5f04712ffe53d691504d13a33b3074b2dde8de8e0b9",
    "wmt_drv.ko": "4ca66da05017f1179a7f980a3308063592b5276574719ac131ddefba3f815979",
}
for name, digest in digests.items():
    path = modules / name
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("V164_HASH " + name)
    symbols = subprocess.check_output(["aarch64-linux-gnu-nm", "-u", path], text=True)
    imports = {line.split()[-1] for line in symbols.splitlines() if line.strip()}
    if "printk" not in imports or "lastbus_timeout_dump" in imports or b"lastbus" in data.lower():
        raise SystemExit("V164_REVIEW " + name)
    print("V164_MODULE", name, "imports", len(imports), "lastbus=0")

entry, label, table = 0x6e0264, 0x1494104, 0x1d97ca8
if (not kernel.startswith(b"lastbus_timeout_dump\0", label) or
        not kernel.startswith(b"\x016%s:%d: not ready\n\0", 0x150c8f7) or
        struct.unpack_from("<6I", kernel, 0x6e02fc) !=
        (0x90007160, 0x90006da1, 0x9123dc00, 0x91041021, 0x52802062, 0x97e7636a)):
    raise SystemExit("V164_LABEL")
pairs = []
for index, (op,) in enumerate(struct.iter_unpack("<i", kernel)):
    pc = index * 4
    if pc + op == entry:
        raise SystemExit(f"V164_PREL32 {pc:#x}")
    if op & 0x9f000000 != 0x90000000 or op & 31 == 31:
        continue
    imm = ((op >> 3) & 0x1ffffc) | ((op >> 29) & 3)
    page = (pc & ~4095) + ((imm ^ 0x100000) - 0x100000) * 4096
    if page not in (entry & ~4095, label & ~4095, table & ~4095):
        continue
    # Окно допускает чередование инструкций. Перезапись регистра не исключена.
    for pos in range(pc + 4, min(pc + 36, len(kernel)), 4):
        add = struct.unpack_from("<I", kernel, pos)[0]
        if add & 0xffc003e0 == 0x91000000 | ((op & 31) << 5):
            address = page + ((add >> 10) & 4095)
            if address in (entry, label, table):
                pairs.append((pc, pos, address))
if pairs != [(0x6e0300, 0x6e0308, label), (0x1711e64, 0x1711e68, table)]:
    raise SystemExit("V164_REVIEW_PAIRS " + str(pairs))
for pc, pos, address in pairs:
    print(f"V164_PAIR {pc:#x} {pos:#x} {address:#x}")
print("V164_ENTRY prel32=0 adrp_add=0 window=8")
