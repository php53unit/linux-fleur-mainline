#!/usr/bin/env python3
"""Заменить только miel-pwrap.ko в проверенном boot v2 Debian с LTE."""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fleur-wifi"))
from boot352 import align, entries, pack, record, unpack


def require(test, what):
    if not test:
        raise ValueError(what)


def build(source, module):
    kernel, ram, dt = unpack(source)
    require(struct.unpack_from("<I", source, 1632)[0] == 0, "recovery_dtbo")
    require(pack(source, kernel, ram, dt) == source, "контрольная сумма исходного boot")
    files, tail = entries(gzip.decompress(ram))
    require(b"insmod /miel-pwrap.ko power_key=1" in files["init"][1], "параметр power_key")
    attrs, old = files["miel-pwrap.ko"]
    require(attrs[4] == 1 and attrs[12] == 0, "формат записи модуля")
    require(module[:6] == b"\x7fELF\x02\x01" and module[16:20] == b"\x01\x00\xb7\x00",
            "ожидается объектный файл ARM64")
    require(b"parmtype=power_key:bool\0" in module, "параметр модуля")
    for name in (b"name=miel_pwrap", b"miel_pwrap_md1_rail411_prepare",
                 b"miel_pwrap_md1_rail411_restore", b"miel_pwrap_md1_rail411_snapshot",
                 b"miel_pwrap_sd", b"miel_pwrap_view_begin"):
        require(name + b"\0" in old and name + b"\0" in module, "интерфейс PWRAP")
    version = [s for s in old.split(b"\0") if s.startswith(b"vermagic=")]
    require(len(version) == 1 and version[0] in module.split(b"\0"), "vermagic")
    attrs[6] = len(module)
    files["miel-pwrap.ko"] = (attrs, module)
    raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", tail, b"")
    updated = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0)
    image = pack(source, kernel, updated, dt)
    require(unpack(image) == [kernel, updated, dt], "компоненты boot")
    require(entries(gzip.decompress(updated)) == (files, tail), "содержимое initramfs")
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("reference", "module", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    image = build(args.reference.read_bytes(), args.module.read_bytes())
    with args.output.open("xb") as out:
        out.write(image)
    print("POWER_BOOT_OK", len(image), sha256(image).hexdigest())


if __name__ == "__main__":
    main()
