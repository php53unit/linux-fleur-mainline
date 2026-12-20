"""Сверка штатного DTB и единственного оверлея из соседнего dtbo.img."""
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

from stock155 import check
from stock129 import image, kernel

overlay = Path(sys.argv[1]).with_name("dtbo.img").read_bytes()
if hashlib.sha256(overlay).hexdigest() != "177788fde7a2db90644cde9fed1a5326fc3291f9ff27b67d9bcef31dbee47fbd":
    raise SystemExit("V157_DTBO_SHA256")

# Смещение относится только к проверенному в v129 образу fleur.
start = 0x1db5840
magic, length = struct.unpack_from(">II", image, start)
count, table = struct.unpack_from(">II", overlay, 16)
if magic != 0xd00dfeed or count != 1:
    raise SystemExit("V157_DTB")
size, offset = struct.unpack_from(">II", overlay, table)
node = "/bus_dbg@10208000"
prop = "mediatek,bus_dbg_con_offset"
with tempfile.TemporaryDirectory() as tmp:
    base, patch, merged = (Path(tmp) / name for name in ("base", "patch", "merged"))
    base.write_bytes(image[start:start+length])
    patch.write_bytes(overlay[offset:offset+size])
    subprocess.run(["fdtoverlay", "-i", base, "-o", merged, patch], check=True)
    for tree in (base, merged):
        def get(key, fmt="x", target=node):
            return subprocess.check_output(["fdtget", "-t", fmt, tree, target, key], text=True).strip()

        reg = [int(x, 16) for x in get("reg").split()]
        delta = int(get(prop), 16)
        if (get("compatible", "s") != "mediatek,bus_dbg-v2" or
                reg != [0, 0x10208000, 0, 4096, 0, 0x10001000, 0, 4096] or delta != 0x2fc):
            raise SystemExit("V157_REG")
        print(f"V157_MAP {tree.name} CON={reg[1]:#x} INFRA={reg[5]+delta:#x}")

        # У Wi-Fi нет собственного interrupt-parent, берём его из корня.
        wifi, gic = "/wifi@18000000", "/interrupt-controller"

        def props(target):
            return set(subprocess.check_output(
                ["fdtget", "-p", tree, target], text=True).splitlines())

        parent = get("interrupt-parent", target="/")
        if (get("compatible", "s", wifi) != "mediatek,wifi" or
                props(wifi) & {"interrupt-parent", "interrupts-extended"} or
                "interrupt-map" in props("/") or
                get("interrupts", target=wifi) != "0 11d 4" or
                parent != get("phandle", target=gic) or
                "interrupt-controller" not in props(gic) or
                get("#interrupt-cells", target=gic) != "3" or
                get("compatible", "s", gic) != "arm,gic-v3"):
            raise SystemExit("V184_ROUTE " + tree.name)
        print("V184_ROUTE", tree.name, parent, "arm,gic-v3 SPI 285 level-high")

        # Любая прямая ссылка на SPI 285 должна содержать ячейку 285.
        # Считаем и отключённые узлы, но не одноимённое значение phandle.
        dts = subprocess.check_output(
            ["dtc", "-qq", "-I", "dtb", "-O", "dts", tree], text=True)
        counts = {"interrupts": 0, "interrupts-extended": 0, "interrupt-map": 0}
        hits = []
        for line in dts.splitlines():
            key, _, value = line.strip().partition(" = ")
            if key not in counts:
                continue
            counts[key] += 1
            if not re.fullmatch(r"<[0-9a-fA-FxX ]+>;", value):
                raise SystemExit("V192_FORMAT " + key)
            cells = [int(x, 0) for x in value[1:-2].split()]
            if 285 in cells:
                hits.append((key, cells))
        expected = 102 if tree == base else 111
        if (tuple(counts.values()) != (expected, 1, 0) or
                hits != [("interrupts", [0, 285, 4])]):
            raise SystemExit("V192_ROUTE " + tree.name)
        print("V192_SCAN", tree.name, *counts.values(), "hits=1")

        # Для LastBus важен порядок обоих ресурсов, включая PERI.
        lb = "/lastbus@10001000"
        status = subprocess.check_output(
            ["fdtget", "-d", "absent", tree, lb, "status"], text=True).strip()
        if (get("compatible", "s", lb) != "mediatek,lastbus-v1" or
                get("reg", "x", lb).split() != "0 10001000 0 1000 0 10003000 0 1000".split() or
                status != "absent"):
            raise SystemExit("V162_LASTBUS_NODE " + tree.name)

        # Общий диапазон не означает обращение к одному и тому же слову.
        for peer, index in (("infracfg_ao@10001000", 0), ("dcm@10001000", 0),
                            ("scpsys@10001000", 0), ("lastbus@10001000", 0),
                            ("adsp_common@10600000", 0), ("consys@18002000", 2)):
            cells = [int(x, 16) for x in get("reg", target="/" + peer).split()]
            if cells[4*index:4*index+4] != reg[4:]:
                raise SystemExit("V158_RANGE " + peer)
            print("V158_RANGE", tree.name, peer, index)

# Порядок of_iomap, добавление смещения и запасной путь при NULL.
check(0x6add98, 0x2a1f03e1, 0x94159d51, 0xb000d215, 0xf9017aa0, 0xb4000340)
check(0x6addc0, 0x52800021, 0x94159d47, 0xb000d208, 0xf9020500, 0xb40002a0)
check(0x6adde8, 0xd0006e81, 0x910fdc21)
if not kernel.startswith(prop.encode() + b"\0", 0x147f3f7):
    raise SystemExit("V157_OFFSET")
check(0x6ade00, 0x37f809c0, 0xb94007e8, 0x8b080288, 0x1400000a)
check(0x6ade30, 0xf9417aa8, 0xb000d209, 0xf901e928)
check(0x6ae0f0, 0xf9417909, 0xb940012b)
check(0x6ae110, 0xf941e94a, 0x910be129, 0xb900012b, 0xb940014a)
print("V157_IMAGE iomap=0,1 fallback=0 separate_reads=2")
