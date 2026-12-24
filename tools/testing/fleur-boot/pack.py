#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Собрать локальный boot v2 Miel из рабочего образа #19 и модулей 6.18."""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fleur-wifi"))
from boot352 import align, entries, pack, record, unpack

RELEASE = "6.18.71-fleur"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def module_field(path, name):
    return subprocess.check_output(["modinfo", "-F", name, str(path)], text=True).strip()


def module_order(files, modules):
    # Реальный init загружает драйверы платы, затем start407 загружает WLAN.
    board = re.findall(rb"insmod /([\w-]+)\.ko", files["init"][1])
    wlan = re.findall(rb"^for mod in ([-\w ]+); do$", files["start407"][1], re.M)
    check(len(wlan) == 1, "неизвестная последовательность запуска WLAN")
    loaded = set()
    for name in board + wlan[0].split():
        path = modules[name.decode() + ".ko"]
        deps = module_field(path, "depends").replace("-", "_")
        missing = set(filter(None, deps.split(","))) - loaded
        check(not missing, f"{path.name}: отсутствуют {sorted(missing)}")
        loaded.add(module_field(path, "name").replace("-", "_"))
    check(len(loaded) == 23 and "conn405" in loaded, "порядок загрузки модулей")


def build(ref, image, external):
    old_k, old_r, dt = unpack(ref)
    check(struct.unpack_from("<I", ref, 1632)[0] == 0, "recovery_dtbo")
    check(pack(ref, old_k, old_r, dt) == ref, "повреждённый boot v2")
    check(b"Linux version 6.16.4-fleur " in gzip.decompress(old_k)
          and b"#19 SMP PREEMPT" in gzip.decompress(old_k), "исходное ядро")
    check(b"xiaomi,miel\0" in dt and b"mediatek,mt6781\0" in dt, "плата")
    check(b"Linux version " + RELEASE.encode() + b" " in image, "новое ядро")
    files, tail = entries(gzip.decompress(old_r))
    check(b"insmod /miel-pwrap.ko power_key=1" in files["init"][1], "кнопка")
    attrs, card = files["check-card"]
    marker = b'test "$(uname -r)" = 6.16.4-fleur'
    check(card.count(marker) == 1 and b"androidboot.slot_suffix=_b" in card, "проверка SD")
    card = card.replace(marker, b'test "$(uname -r)" = ' + RELEASE.encode())
    attrs[6] = len(card)
    files["check-card"] = attrs, card
    # При ранней регистрации regulator в 6.18 проба может быть отложена.
    # Повторяем только регистрацию поставщика, до провайдера и старта радио.
    attrs, init = files["init"]
    load = b'    insmod /miel-wifi-resources.ko || echo "MIEL-WIFI-RESOURCES UNAVAILABLE" >/dev/console'
    check(init.count(load) == 1 and init.index(load) < init.index(b"insmod /prov391.ko"),
          "порядок регистрации ресурсов Wi-Fi")
    retry = b"""    if ! insmod /miel-wifi-resources.ko; then
        busybox sleep 1
        insmod /miel-wifi-resources.ko || echo "MIEL-WIFI-RESOURCES UNAVAILABLE" >/dev/console
    fi"""
    init = init.replace(load, retry)
    attrs[6] = len(init)
    files["init"] = attrs, init
    paths = list(external.rglob("*.ko"))
    modules = {path.name: path for path in paths}
    required = {name for name in files if name.endswith(".ko")}
    check(len(paths) == len(modules) == len(required) == 25 and modules.keys() == required,
          f"состав модулей: {sorted(modules.keys() ^ required)}")
    for name, path in modules.items():
        data = path.read_bytes()
        attrs, old = files[name]
        check(data[:6] == b"\x7fELF\x02\x01" and data[16:20] == b"\x01\x00\xb7\x00", name)
        check(attrs[4] == 1 and attrs[12] == 0, name)
        check(module_field(path, "vermagic").split()[0] == RELEASE, name)
        check(b"name=" + module_field(path, "name").encode() + b"\0" in old, name)
        if name == "miel-pwrap.ko":
            for symbol in (b"miel_pwrap_md1_rail411_prepare", b"miel_pwrap_md1_rail411_restore",
                           b"miel_pwrap_md1_rail411_snapshot", b"miel-mt6366-rtc",
                           b"parmtype=power_key:bool"):
                check(symbol + b"\0" in data, symbol)
        attrs[6] = len(data)
        files[name] = attrs, data
    module_order(files, modules)
    raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", tail, b"")
    ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0)
    result = pack(ref, gzip.compress(image, mtime=0), ram, dt)
    kernel, archive, new_dt = unpack(result)
    check(gzip.decompress(kernel) == image and new_dt == dt, "ядро или DT")
    check(entries(gzip.decompress(archive)) == (files, tail), "содержимое initramfs")
    check(pack(result, kernel, archive, new_dt) == result, "контрольная сумма")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("reference", "image", "external", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    blob = build(args.reference.read_bytes(), args.image.read_bytes(), args.external)
    with args.output.open("xb") as f:
        f.write(blob)
    print("FLEUR_BOOT_OK", len(blob), sha256(blob).hexdigest())
