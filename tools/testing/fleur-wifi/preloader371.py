"""Только статическая проверка архивного preloader V14.0.6.0.TKERUXM."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import sys

from lk355 import require

data = Path(sys.argv[1]).read_bytes()
require(sha256(data).hexdigest() == "2f8e72dcf46a9944a6b54ff141d0ea9e4264e2ab3d954490f53fa2acc5b01936", "preloader")
for pc, code in {
    0x2a02c: "d6f7fafb",
    0x824: "f7b500f07bff314c7c442468206001f03ff8",
    0x872: "234d234f7d447f4420e0",
    0x175c: "9df80c109df80e20114801f00f0102f00f0291427844acbf00240124",
    0x18f2: "14f8140cc0f3021009b030bd",
    0x1a84: "03eb440414f8140cc009",
    # Ветка с ненулевым retry и отдельная ветка с уже нулевым retry.
    0x894: "01f09cf801f074f801301bd02068294602222df0f8ffd8b9022039462760fff793ff206800f0fcff064601f061f848b9206801f0bff878b92068002ee0d001f019f809e0",
    0x8d8: "0c4b02227b441b681a6003e0256001202946e2e7",
    0x1944: "14f81c3cc3f3021222b1073262f3061304f81c3c01212846fff774fd011e06da",
    0x1a06: "0121684603eb440414f81c3c03f07f036ff3030304f81c3cfff713fd011e06da",
    0x19ac: "9df80c301b0708d19df80e3013f00f0f0cbf4ff0ff30002000e00020",
    0x7dc: "38b5054608460c4600f0e8ff88b9284600f014fe68b1",
    0x182c: "002308aa0221",
    0x1854: "13f81c2c42f00f0203f81c2c08ab1c4414f81c3c03f00f020f2a02bf0e2262f3030304f81c3cfff7e5fd",
    # Сохранение включает обновление копии и отдельный вызов записи.
    0x1490: "b9f1000f40f08280",
    0x1498: "8c4c844e7c446368b146b34273d020230094019338464ff40062002327f0b8fd",
    0x15be: "28464f4c",
    0x15c2: "fff75dfe29467c44202200262877c0f307236b77c0f30743000eab77e87720462df04ff92d7d012d40d1b9f1020f3dd1",
    0x166e: "284b38464ff400627b44009320230193002327f010fd002805dc",
}.items():
    require(data.startswith(bytes.fromhex(code), pc), hex(pc))
for pc, offset, name in ((0x87a, 0x900, b"_a"), (0x87c, 0x904, b"_b"), (0x146a, 0x16b8, b"misc")):
    require(data.startswith(name + b"\0", pc + unpack_from("<I", data, offset)[0]), "literal")
# Сравниваем адреса копии при чтении, обновлении и передаче на запись.
cache = {pc + unpack_from("<I", data, literal)[0] for pc, literal in
         ((0x14a0, 0x16cc), (0x15cc, 0x1700), (0x167a, 0x1710))}
require(len(cache) == 1, "boot control cache")
print("V371_PRELOADER retry=3bit success=bit7 durable=unknown")
