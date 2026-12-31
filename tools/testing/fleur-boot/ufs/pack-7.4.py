#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Собрать boot v2 только для Miel с проверенным корнем UFS и базой A №18."""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess

from build import HERE, boot, check, contents, tree
from build_move import pack_ram

BASE = "f61f923d6e1772f773a303972113b63157aa3da64a6c94164797a6b3e7e29d62"
RELEASE = "7.4.0-fleur"
MAGIC = b"vermagic=7.4.0-fleur SMP preempt mod_unload aarch64\0"


def digest(data):
    return sha256(data).hexdigest()


def once(data, old, new):
    check(data.count(old) == 1, "нет однозначной точки замены")
    return data.replace(old, new)


def check_gpio(nodes):
    pin = nodes["/pinctrl"]
    check(pin["compatible"] == b"mediatek,mt6781-pinctrl\0"
          and pin["#gpio-cells"] == struct.pack(">I", 2), "контроллер GPIO")
    signal = pin["phandle"] + struct.pack(">II", 200, 0)
    pmic = nodes["/pwrap@1000d000/mt6358-pmic/mt-pmic"]
    check(pmic["pmic,init_gpio"] == nodes["/scp_dvfs"]["vsram_chk_gpio"] == signal,
          "вход выбора питания модема и SCP")


def check_ko(name, data):
    module = name.removesuffix(".ko").replace("-", "_").encode()
    check(MAGIC in data and b"name=" + module + b"\0" in data, name)


def make(base, kit):
    check(digest(base) == BASE, "нужен исходный образ A №18")
    _, ram, dt = boot.unpack(base)
    check_gpio(tree(dt))
    for target in (b"sleep", b"suspend", b"hibernate", b"hybrid-sleep"):
        check(b"systemd.mask=" + target + b".target" in base[:2048], "маска сна")
    kernel = kit / "build"
    image = (kernel / "arch/arm64/boot/Image.gz").read_bytes()
    raw = gzip.decompress(image)
    check(raw == (kernel / "arch/arm64/boot/Image").read_bytes()
          and raw[56:60] == b"ARM\x64" and struct.unpack_from("<Q", raw, 8)[0] == 0
          and b"Linux version 7.4.0-fleur " in raw
          and b"MT6781 UniPro local version" in raw, "ядро MT6781")
    old = contents(ram)
    files = old.copy()

    def put(name, data, mode=0o100600):
        check(name not in files, "дубликат " + name)
        files[name] = mode, data

    def replace(name, data):
        files[name] = old[name][0], data

    modules = list((kit / "external").rglob("*.ko")) + list((kit / "ufs").glob("*.ko"))
    paths = {p.name: p for p in modules}
    check(len(modules) == len(paths) == 27, "набор внешних модулей")
    for p in (kit / "owners/kernel/clk/miel-usb-clocks.ko", kit / "wake/pwrap/miel-pwrap.ko",
              kit / "tiny/fleur_tinysys.ko"):
        paths[p.name] = p
    check(set(paths) == {n for n in old if n.endswith(".ko")}, "набор модулей №18")
    for name, path in paths.items():
        data = path.read_bytes()
        params = rb"\x00parmtype=([^\x00]+)"
        check(set(re.findall(params, old[name][1])) == set(re.findall(params, data)),
              "параметры " + name)
        replace(name, data)
    for key in (b"stpgps\0", b"stpgps2\0", b"gps412_state:", b"bt411_enable:"):
        check(key in files["conn405.ko"][1], "комплектация conn405")
    platform = (HERE / "root-platform.sh").read_bytes()
    replace("platform", once(platform, b"6.18.71-fleur", RELEASE.encode()))
    for name in ("usb-open", "check-card"):
        replace(name, once(old[name][1], b"6.18.71-fleur", RELEASE.encode()))
    lte = kit / "lte" / ("boot-" + RELEASE)
    hashes = json.loads((lte / "modules.json").read_bytes())
    for name in ("fleur-ccci.ko", "fleur-md1-provider.ko", "fleur-md1-start.py"):
        data = (lte / name).read_bytes()
        check(digest(data) == hashes[name], "комплект LTE " + name)
        put(name, data)
    put("modules.json", (lte / "modules.json").read_bytes())
    replace("ufs-cellular.py", once(old["ufs-cellular.py"][1], b"BUNDLES = {\n",
            b'BUNDLES = {\n    "7.4.0-fleur": Path("/run/fleur-ufs/boot-7.4.0-fleur"),\n'))
    for p in (kernel / "drivers/hid/uhid.ko", kernel / "fs/fuse/fuse.ko"):
        put(p.name, p.read_bytes())
    sd = (HERE.parents[1] / "fleur-phone/installed/microsd/miel-sd.service").read_bytes()
    sd = once(sd, b"6.18.71-fleur", RELEASE.encode())
    put("miel-sd74.service", once(sd, b"/usr/local/lib/miel-sd/", b"/run/fleur-ufs/"), 0o100644)
    put("tiny74.sha256", (digest(files["fleur_tinysys.ko"][1])
        + "  /run/fleur-ufs/fleur_tinysys.ko\n"
          "a8c2ef7ff5683e04f6b22fa4d72bf502d12da8422681d5659d0ba5710c55e4c3"
          "  /usr/local/libexec/fleur-sensors/waydroid-sensord\n").encode())
    init = once(old["init"][1], b"""cp /fleur_tinysys.ko /run/fleur-ufs/ || echo 'TinySys copy failed' >/dev/console
""", b"")
    marker = b"setup_cellular() {\n"
    replace("init", once(init, marker, (HERE / "runtime-7.4.sh").read_bytes() + marker))
    for name, (_, data) in files.items():
        if name.endswith(".ko"):
            check_ko(name, data)
        if name in ("init", "platform", "usb-open", "check-card"):
            subprocess.run(["sh", "-n"], input=data, check=True)
        if name in ("ufs-cellular.py", "fleur-md1-start.py"):
            compile(data, name, "exec")
    archive = pack_ram(files, boot.entries(gzip.decompress(ram))[0])
    result = boot.pack(base, image, archive, dt)
    check(len(result) <= 64 * 1024**2 and contents(archive) == files
          and boot.unpack(result) == [image, archive, dt]
          and boot.pack(result, image, archive, dt) == result, "проверка boot v2")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "kit", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    result = make(args.base.read_bytes(), args.kit)
    with open(args.output, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as stream:
        stream.write(result)
    print("MIEL74 A", len(result), digest(result))
