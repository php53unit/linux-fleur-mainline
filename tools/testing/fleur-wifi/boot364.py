"""Сравнение архивного boot Xiaomi и v351 без обращения к разделам."""
import gzip
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import subprocess
import sys

from boot352 import align, entries, unpack
from lk355 import layout, require
from ready352 import PIN


def tree(blob):
    k, ka, r, ra, second, _, tags, page, version = unpack_from("<9I", blob, 8)
    require(blob[:8] == b"ANDROID!" and (page, version, second) == (2048, 2, 0), "boot v2")
    require(unpack_from("<IQ", blob, 1632) == (0, 0), "recovery DTBO")
    size, dest = unpack_from("<IQ", blob, 1648)
    require((ra, tags, dest) == (0x47c80000, 0x4bc80000, tags), "addresses")
    start = page + align(k, page) + align(r, page)
    data = blob[start:start + size]
    require(len(data) == size and unpack_from(">16I", data) ==
            (0xd7b7ab1e, size, 32, 32, 1, 32, page, 0, size - 64, 64, 0, 0, 0, 0, 0, 0), "DT table")
    require(unpack_from(">II", data, 64) == (0xd00dfeed, size - 64), "FDT")
    return ka, data[64:]


def prop(dt, node, key, fmt="s"):
    return subprocess.check_output(["fdtget", "-t", fmt, "-", node, key], input=dt).decode().split()


stock, diag = (Path(p).read_bytes() for p in sys.argv[1:])
require(sha256(stock).hexdigest() == "2efabaa3246b9017c05a7f3b60f4c9bc24a9f92666a2744fa8101606cc0a2c6d", "stock")
require(sha256(diag).hexdigest() == PIN, "v351")
layout(diag)
old_addr, old = tree(stock)
addr, dt = tree(diag)
require((old_addr, addr) == (0x40080000, 0x40000000), "kernel")
kernel, ram, _ = unpack(diag)
require(unpack_from("<Q", gzip.decompress(kernel), 8)[0] == 0, "Image text_offset")
require(stock[-64:-60] == b"AVBf" and diag[-64:-60] != b"AVBf", "footer")
require("mediatek,MT6781" in prop(old, "/", "compatible"), "stock SoC")
require({"xiaomi,miel", "xiaomi,fleur", "mediatek,MT6781"} <= set(prop(dt, "/", "compatible")), "board")
for node in ("/ufshci@11270000", "/msdc0@11230000", "/msdc1@11240000"):
    require(prop(dt, node, "status") == ["disabled"], node)
require(not any(x.startswith("androidboot.slot") for x in prop(dt, "/chosen", "bootargs")), "slot")
# usable-memory-range не заменяет reg при проверке в исходном init.
require(prop(dt, "/memory", "reg", "x") == "0 40000000 0 3e605000".split(), "memory")
require(prop(dt, "/chosen", "linux,usable-memory-range", "x") == "0 40000000 2 0".split(), "range")
init = entries(gzip.decompress(ram))[0]["init"][1]
require(b"/proc/device-tree/memory/reg" in init and b"00000000400000000000000200000000" in init, "init")
print("V364_BOOT_OK v2=both soc=MT6781 memory_fixup=required avb_acceptance=unknown")
