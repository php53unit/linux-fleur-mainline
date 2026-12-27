#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Адаптация сервисного boot v2 для штатного наложения A на Miel."""
import argparse
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from build import HCI, PHY, INFRA, audio, boot, check, contents, tree

DT_A = "a3ad7e28d2713bda7b1ecaac5616d469ed61d476fc0a61e886d8aa7b1f1b0073"
DT_B_LINUX = "706c9f14162daf2744052dab21020575c92d2b5414ae213e3a1ef7a4edaa6a4c"
OVERLAY_A = "a876aaefbe345cab43d2d82477c7123c9f188575efbd757c04db9c2170d4e659"
OVERLAY_B = "0b969967115432bec6959f5cc60e13e8981d0564e6fe6b464c9bc85d423217ad"
SYMS = "/__symbols__"
CAM = "/camera_af_hw_node"
I2C = "/i2c9@11019000"
TYPEC = I2C + "/usb_type_c@4e"
OFF = b"disabled\0"


def reference_dtb(path):
    # Эталон из пакета Lineage может содержать выравнивание раздела за концом boot.
    data = path.read_bytes()
    if data.startswith(b"ANDROID!"):
        k, _, r, _, second, _, _, page, version = struct.unpack_from("<9I", data, 8)
        recovery = struct.unpack_from("<I", data, 1632)[0]
        size = struct.unpack_from("<I", data, 1648)[0]
        check((page, version, second, recovery) == (2048, 2, 0, 0), "формат эталона A")
        start = page + boot.align(k, page) + boot.align(r, page)
        check(start + size <= len(data), "границы эталонного DTB")
        data = data[start:start + size]
    check(sha256(data).hexdigest() == DT_A, "ожидается базовое дерево A")
    return data


def overlay(path, digest):
    blob = path.read_bytes()
    check(sha256(blob).hexdigest() == digest, "DTBO не совпадает с замером раздела")
    total = struct.unpack_from(">I", blob, 4)[0]
    return audio["unpack_tree"](blob[:total])[0]


def add_targets(raw):
    orig = tree(raw)
    check(sha256(raw).hexdigest() == DT_B_LINUX, "ожидается DTB Linux B #7")
    check(CAM not in orig and TYPEC not in orig and orig[I2C]["status"] == OFF and
          orig[SYMS]["mt6370_typec"] == b"/type_c_port0\0", "исходные пути")
    handles = [int.from_bytes(n["phandle"], "big") for n in orig.values() if "phandle" in n]
    first = max(handles) + 1
    lib = ctypes.CDLL("libfdt.so.1")
    ptr, name, num = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
    lib.fdt_open_into.argtypes = [ptr, ptr, num]
    lib.fdt_path_offset.argtypes = [ptr, name]
    lib.fdt_add_subnode.argtypes = [ptr, num, name]
    lib.fdt_setprop.argtypes = [ptr, num, name, ptr, num]
    lib.fdt_pack.argtypes = [ptr]
    buf = ctypes.create_string_buffer(len(raw) + 4096)
    check(lib.fdt_open_into(raw, buf, len(buf)) == 0, "открытие DTB")

    def offset(path):
        pos = lib.fdt_path_offset(buf, path.encode())
        check(pos >= 0, path)
        return pos

    def prop(path, key, data):
        # После изменения структуры смещения узлов могут сдвинуться.
        check(lib.fdt_setprop(buf, offset(path), key.encode(), data, len(data)) == 0, key)

    # Наложение LK требует реальные phandle. Не назначаем драйвер камеры или Type-C.
    for i, (name, path) in enumerate((("camera_af_hw_node", CAM), ("mt6370_typec", TYPEC))):
        parent, node = path.rsplit("/", 1)
        check(lib.fdt_add_subnode(buf, offset(parent or "/"), node.encode()) >= 0, path)
        prop(path, "phandle", struct.pack(">I", first + i))
        prop(path, "status", OFF)
        prop(SYMS, name, path.encode() + b"\0")
    prop(TYPEC, "reg", struct.pack(">I", 0x4e))
    check(lib.fdt_pack(buf) == 0, "упаковка DTB")
    result = buf.raw[:struct.unpack_from(">I", buf, 4)[0]]
    updated = tree(result)
    check(set(updated) == set(orig) | {CAM, TYPEC}, "лишние узлы")
    for name in orig:
        if name != SYMS:
            check(updated[name] == orig[name], name)
    check(updated[SYMS] == {**orig[SYMS], "camera_af_hw_node": CAM.encode() + b"\0",
                            "mt6370_typec": TYPEC.encode() + b"\0"}, "посторонние ссылки")
    check(raw[40:struct.unpack_from(">I", raw, 8)[0]] ==
          result[40:struct.unpack_from(">I", result, 8)[0]], "резервы памяти")
    return result


def apply(raw, dtbo, fail=False):
    with tempfile.TemporaryDirectory() as tmp:
        base, layer, output = (Path(tmp) / s for s in ("base", "layer", "output"))
        base.write_bytes(raw)
        layer.write_bytes(dtbo)
        p = subprocess.run(["fdtoverlay", "-i", base, "-o", output, layer], capture_output=True)
        if fail:
            check(p.returncode and b"FDT_ERR_NOTFOUND" in p.stderr, "не воспроизведён отказ A")
            return
        p.check_returncode()
        return tree(output.read_bytes())


def validate(old, new, stock, a, b):
    apply(old, a, fail=True)
    good = apply(old, b)
    reference = tree(stock)
    links = tree(a)["/__fixups__"]
    nodes = tree(new)
    check(len(links) == 52, "число ссылок")
    for symbol in links:
        target = nodes[SYMS][symbol]
        check(target == reference[SYMS][symbol] and
              "phandle" in nodes[target.rstrip(b"\0").decode()], symbol)
    merged = apply(new, a)
    for path in (CAM, TYPEC):
        check("compatible" not in merged[path], path)
    check(merged[I2C]["status"] == OFF and merged[TYPEC]["status"] == OFF, "I2C9")
    check(all(merged[p]["status"] == OFF for p in (HCI, PHY, INFRA)), "UFS при старте")
    check(merged["/chosen"]["xiaomi,miel-v9-root"] == b"msdc1\0", "маркер SD")
    guarded = ("/", "/memory", "/reserved-memory", HCI, PHY, INFRA, "/soc")
    for path in good.keys() | merged.keys():
        if path in guarded or path.startswith(("/soc/", "/reserved-memory/")):
            check(merged.get(path) == good.get(path), path)
    handles = [n["phandle"] for n in merged.values() if "phandle" in n]
    check(len(set(handles)) == len(handles), "повтор phandle")
    print("PASS Linux+B, Linux+A FDT_ERR_NOTFOUND, исправленный Linux+A", len(links), "ссылок")


def make(source, stock, a, b):
    k, r, d = boot.unpack(source)
    check(boot.pack(source, k, r, d) == source, "контроль boot")
    files = contents(r)
    check(b"sh /usb-service" in files["init"][1] and
          b"androidboot.slot_suffix=_a" in files["init"][1] and
          not {"root-map", "sd-root", "handoff"} & files.keys(), "сервисный init A")
    old = audio["unpack_tree"](d)[0]
    new = add_targets(old)
    validate(old, new, stock, a, b)
    # В штатном boot A хранится голый FDT. Наложение добавит LK ровно один раз.
    header = bytearray(source[:2048])
    struct.pack_into("<I", header, 1648, len(new))
    image = boot.pack(header, k, r, new)
    check(boot.unpack(image) == [k, r, new] and boot.pack(image, k, r, new) == image,
          "сверка boot v2 A")
    return image


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("service", "dtb_a", "dtbo_a", "dtbo_b", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    data = make(args.service.read_bytes(), reference_dtb(args.dtb_a),
                overlay(args.dtbo_a, OVERLAY_A), overlay(args.dtbo_b, OVERLAY_B))
    with open(args.output, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as dst:
        dst.write(data)
    print("MIEL USB A", len(data), sha256(data).hexdigest())
