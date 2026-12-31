#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""v23 только из проверенного UFS A. Без старта SCP в initramfs."""
import gzip
from hashlib import sha256
from pathlib import Path
from struct import unpack_from, pack_into
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fleur-boot/ufs"))
from build import boot, check, contents, tree
from build_move import pack_ram

NODES = ("/scp@10500000", "/scp_dvfs", "/reserved-memory/reserve-memory-scp_share")
DONOR = "cb0415af0eb5af8005d0ca47b0347dda1bb882056f48db24537090de8a437f21"


def enable(dt):
    # Вместо освободившегося слова кладём FDT_NOP, сохраняем смещения.
    want = tree(dt)
    result = bytearray(dt)
    for node in NODES:
        check(want[node]["status"] == b"disabled\0", node)
        where = dt.index(node.split("/")[-1].encode() + b"\0")
        where = dt.index(b"disabled\0", where)
        check(unpack_from(">II", dt, where - 12) == (3, 9), "status prop")
        pack_into(">I", result, where - 8, 5)
        pack_into(">8sI", result, where, b"okay", 4)
        want[node]["status"] = b"okay\0"
    check(len(dt) == len(result) and tree(bytes(result)) == want, "состав DT")
    check(dt[:248] == result[:248] and "reg" not in want[NODES[2]], "резервы LK")
    return bytes(result)


def main(src, owners, driver, out):
    blob = src.read_bytes()
    check(sha256(blob).hexdigest() == DONOR, "донор v22 A")
    kernel, ram, dt = boot.unpack(blob)
    files = contents(ram)
    original, _ = boot.entries(gzip.decompress(ram))
    check(b"androidboot.slot_suffix=_a" in files["start407"][1], "слот A")
    for path, marker in ((owners / "kernel/clk/miel-usb-clocks.ko", b"miel_scp_clk_split449"),
                         (owners / "pwrap/miel-pwrap.ko", b"miel_scp_power449"),
                         (driver / "fleur_tinysys.ko", b"fleur-tinysys")):
        data = path.read_bytes()
        check(data.startswith(b"\x7fELF\2\1") and marker in data and b"model-dual" not in data
              and b"vermagic=6.18.71-fleur SMP preempt mod_unload aarch64\0" in data, path.name)
        files[path.name] = (files.get(path.name, (0o100600,))[0], data)
    anchor = b"mkdir -m 700 /run/fleur-ufs || stop_root cellular-dir\n"
    mode, init = files["init"]
    check(init.count(anchor) == 1, "init v22")
    copy = b"cp /fleur_tinysys.ko /run/fleur-ufs/ || echo 'TinySys copy failed' >/dev/console\n"
    files["init"] = (mode, init.replace(anchor, anchor + copy))
    dt2 = enable(dt)
    result = boot.pack(blob, kernel, pack_ram(files, original), dt2)
    k, r, d = boot.unpack(result)
    check(k == kernel and contents(r) == files and d == dt2, "сверка A")
    check(boot.pack(result, k, r, d) == result and len(result) <= 64 << 20, "упаковка")
    out.mkdir()
    (out / "init").write_bytes(files["init"][1])
    (out / "Image").write_bytes(gzip.decompress(k))
    (out / "miel.dtb").write_bytes(d)
    (out / "fleur-v23-a.img").write_bytes(result)
    print("V23_A", len(result), sha256(result).hexdigest(),
          "conn405", sha256(files["conn405.ko"][1]).hexdigest())


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
