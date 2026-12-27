#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Единственное изменение проверенного образа UFS A v12 — модуль владельца."""
import argparse
import gzip
import os
import sys
from pathlib import Path
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fleur-boot/ufs"))
from build import boot, check, contents
from build_move import pack_ram

def make(blob, module):
    check(sha256(blob).hexdigest() ==
          "82fa6e08726162c543dee1c7cbe9e155446795955d07604dc5de1e013b339157", "донор v12 A")
    kernel, ram, dt = boot.unpack(blob)
    files = contents(ram)
    original, _ = boot.entries(gzip.decompress(ram))
    check(b"androidboot.slot_suffix=_a" in files["start407"][1], "слот A")
    check(all(s in module for s in (b"name=conn405\0", b"androidboot.slot_suffix=_a\0",
          b"stpgps\0", b"stpgps2\0", b"gps412_state", b"bt411_state",
          b"vermagic=6.18.71-fleur SMP preempt mod_unload aarch64\0"))
          and b"mock_gps412" not in module and b"mock-kernel411" not in module, "conn405")
    files["conn405.ko"] = (files["conn405.ko"][0], module)
    out = boot.pack(blob, kernel, pack_ram(files, original), dt)
    k, r, d = boot.unpack(out)
    check(k == kernel and d == dt and contents(r) == files and
          len(out) <= 64 << 20 and boot.pack(out, k, r, d) == out, "сверка A")
    return out

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("v12", "module", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    result = make(a.v12.read_bytes(), a.module.read_bytes())
    with a.output.open("xb") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(result)
    print(sha256(result).hexdigest(), len(result))

