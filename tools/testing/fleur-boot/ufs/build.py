#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Сборка на ПК. По умолчанию только инвентаризация UFS без монтирования."""
import argparse
import ctypes
import gzip
from hashlib import sha256
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
from uuid import UUID

HERE = Path(__file__).resolve().parent
AUDIO = HERE.parents[1] / "fleur-audio"
audio = runpy.run_path(str(AUDIO / "pack-audio.py"))
boot = audio["boot"]
tree = runpy.run_path(str(AUDIO / "inspect-dtb.py"))["tree"]
check = audio["require"]

DONOR = "7ec63aa6e8e773363624c654fe4bb653fb62c9169e6783ab3aae035431341832"
SD_UUID = "8aa685ec-dbc8-4f43-a324-5ea50c9dbf89"
HCI = "/ufshci@11270000"
PHY = "/ufs_mphy@11cc0000"
INFRA = "/infracfg_ao@10001000"


def root_map(line, uuid):
    tag, kind, part, start, size, total = line.strip().split()
    check((tag, kind) == ("MIEL-UFS", "MAP"), "нет отчёта диагностики")
    for value in (part, uuid):
        check(str(UUID(value)) == value and UUID(value).int, "неверный UUID")
    check(uuid not in (part, SD_UUID), "нужен новый UUID файловой системы")
    start, size, total = (int(n) for n in (start, size, total))
    gib = 1 << 21  # Количество секторов по 512 байт.
    check(0 < start < start + size < total and 100*gib <= size < 115*gib and
          total < 121*gib and not (start | size | total) % 8, "геометрия UFS Miel")
    return f"{uuid} {part} {start} {size} {total}\n".encode("ascii")


def prepare_dt(source):
    raw, table = audio["unpack_tree"](source)
    orig = tree(raw)
    check(orig["/"]["compatible"].startswith(b"xiaomi,miel\0") and
          orig[HCI]["status"] == orig[PHY]["status"] == b"disabled\0" and
          orig["/chosen"]["xiaomi,miel-v9-root"] == b"msdc1\0", "исходная плата B")
    # Операция delete-property в dtso не удаляет свойство базового DTB.
    # Не связываем HCI с отключённым регулятором старого PWRAP.
    lib = ctypes.CDLL("libfdt.so.1")
    lib.fdt_path_offset.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.fdt_nop_property.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
    data = ctypes.create_string_buffer(raw, len(raw))
    for path, prop in [(HCI, "vcc-supply"), (HCI, "vcc-fixed-regulator"),
                       ("/chosen", "xiaomi,miel-v9-root")]:
        offset = lib.fdt_path_offset(data, path.encode())
        check(offset >= 0 and lib.fdt_nop_property(data, offset, prop.encode()) == 0, prop)
    with tempfile.TemporaryDirectory() as tmp:
        base, overlay, output = (Path(tmp) / s for s in ("base", "overlay", "output"))
        base.write_bytes(data.raw)
        subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o", overlay,
                        HERE / "miel-ufs.dtso"], check=True)
        subprocess.run(["fdtoverlay", "-i", base, "-o", output, overlay], check=True)
        result = output.read_bytes()
    nodes = tree(result)
    hci, phy = nodes[HCI], nodes[PHY]
    check(nodes["/__symbols__"] == {**orig["/__symbols__"],
          "ufs_clocks": (INFRA + "/ufs-clocks\0").encode(),
          "ufs_reset": (INFRA + "/reset-controller\0").encode(),
          "mphy": (PHY + "\0").encode()}, "ссылки DT")
    for path, props in orig.items():
        if path not in (INFRA, HCI, PHY, "/chosen", "/__symbols__"):
            check(nodes[path] == props, f"посторонняя правка DT {path}")
    check(nodes["/chosen"] == {k: v for k, v in orig["/chosen"].items()
                               if k != "xiaomi,miel-v9-root"}, "chosen")
    check(hci["reg"] == orig[HCI]["reg"] and phy["reg"] == orig[PHY]["reg"] and
          hci["interrupts"] == struct.pack(">3I", 0, 289, 4) and
          hci["status"] == phy["status"] == nodes[INFRA]["status"] == b"okay\0" and
          hci["phys"] == phy["phandle"] and "vcc-supply" not in hci and
          b"mediatek,mt6785-ufshci\0" in hci["compatible"], "HCI/PHY")
    clocks = nodes[INFRA + "/ufs-clocks"]["phandle"]
    resets = nodes[INFRA + "/reset-controller"]["phandle"]
    for props, key, ref, indices in [(hci, "clocks", clocks, range(4)),
                                     (phy, "clocks", clocks, (1, 2)),
                                     (hci, "resets", resets, range(3))]:
        check(props[key] == b"".join(ref + struct.pack(">I", n) for n in indices), key)
    return audio["pack_tree"](result, table)


def archive(files):
    raw = bytearray()
    for ino, (name, (mode, data)) in enumerate(files.items(), 1):
        fields = [ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name)+1, 0]
        raw.extend(boot.record(name, fields, data))
    raw.extend(boot.record("TRAILER!!!", [0]*11 + [11, 0], b""))
    return gzip.compress(raw.ljust(boot.align(len(raw), 512), b"\0"), mtime=0)


def contents(ram):
    entries, _ = boot.entries(gzip.decompress(ram))
    return {key: (attrs[1], body) for key, (attrs, body) in entries.items()}


def build(source, module, manifest=None):
    check(sha256(source).hexdigest() == DONOR, "ожидается проверенный boot_b #7")
    kernel, old_ram, old_dt = boot.unpack(source)
    check(boot.pack(source, kernel, old_ram, old_dt) == source, "контроль boot_b")
    check(module[:6] == b"\x7fELF\x02\x01" and module[16:20] == b"\x01\0\xb7\0" and
          b"name=miel_ufs_clocks\0" in module and
          b"vermagic=6.18.71-fleur SMP preempt mod_unload aarch64\0" in module,
          "модуль UFS для ядра 6.18.71-fleur")
    # Берём только BusyBox. Службы, ключи и привязанные к SD проверки B не переносим.
    files = {d: (0o40755, b"") for d in ("bin", "dev", "proc", "sys", "run", "newroot")}
    files["bin/busybox"] = (0o100755, contents(old_ram)["bin/busybox"][1])
    files["init"] = (0o100755, (HERE / "init").read_bytes())
    files["check"] = (0o100644, (HERE / "check.sh").read_bytes())
    files["platform"] = (0o100644, (HERE / "platform.sh").read_bytes())
    files["miel-ufs-clocks.ko"] = (0o100600, module)
    if manifest is not None:
        files["root-map"] = (0o100400, manifest)
    ram, dt = archive(files), prepare_dt(old_dt)
    header = bytearray(source[:2048])
    struct.pack_into("<I", header, 1648, len(dt))
    output = boot.pack(header, kernel, ram, dt)
    check(boot.unpack(output) == [kernel, ram, dt] and contents(ram) == files,
          "проверка собранного образа A")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("donor", type=Path)
    parser.add_argument("module", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--map-file", type=Path, help="одна строка MIEL-UFS MAP")
    parser.add_argument("--uuid", help="UUID новой ext4 на UFS")
    args = parser.parse_args()
    check(bool(args.map_file) == (args.uuid is not None), "нужны и карта, и UUID")
    manifest = root_map(args.map_file.read_text(), args.uuid) if args.map_file else None
    blob = build(args.donor.read_bytes(), args.module.read_bytes(), manifest)
    with open(args.output, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as out:
        out.write(blob)
    print("MIEL-UFS", "ROOT" if manifest else "INVENTORY", len(blob), sha256(blob).hexdigest())


if __name__ == "__main__":
    main()
