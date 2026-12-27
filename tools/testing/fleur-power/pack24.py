#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Подготовить v24 A из проверенной v23 с кнопками и TinySys."""
import gzip
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fleur-boot/ufs"))
from build import boot, check, contents, tree
from build_move import pack_ram

V23 = "3a28de36a8364575075d2fab1632acb370dd5f15f47ac36b3e9a11b8688e5447"
V23_PW = "3893e1ad59cd2827ccc039792fd2b7cf8ee7a5b61955e214c75c5030aee7497b"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make(source, module):
    check(digest(source) == V23, "нужна проверенная v23 A")
    kernel, ram, dt = boot.unpack(source)
    check(boot.pack(source, kernel, ram, dt) == source, "контрольная сумма v23")
    head = source[:2048]
    cmd = head[64:576].split(b"\0", 1)[0].split()
    check(cmd.count(b"cpuidle.off=1") == 1 and b"systemd.mask=suspend.target" in cmd,
          "флаги загрузки")
    # Состояния CPUOFF остаются выключенными до индивидуальной проверки.
    image = gzip.decompress(kernel)
    nodes = tree(dt)
    for name in ("cpuoff_l", "cpuoff_b"):
        node = nodes["/cpus/idle-states/" + name]
        check(node.get("xiaomi,miel-idle-opt-in") == b"" and
              node["arm,psci-suspend-param"] == bytes.fromhex("00010001"), name)
    check(b"xiaomi,miel-idle-opt-in\0" in image, "отсутствует защита CPUOFF")
    files = contents(ram)
    old, _ = boot.entries(gzip.decompress(ram))
    mode, prev = files["miel-pwrap.ko"]
    check(digest(prev) == V23_PW and b"androidboot.slot_suffix=_a" in files["init"][1],
          "базовый PWRAP и A")
    check(module.startswith(b"\x7fELF\2\1") and
          b"wake24\0" in module and b"miel-wake\0" in module and
          b"vermagic=6.18.71-fleur SMP preempt mod_unload aarch64\0" in module and
          b"miel_scp_power449" in module and b"test_power_key" not in module, "модуль v24")
    files["miel-pwrap.ko"] = mode, module
    head = head.replace(b"cpuidle.off=1", b"cpuidle.off=0", 1)
    result = boot.pack(head, kernel, pack_ram(files, old), dt)
    k, r, d = boot.unpack(result)
    check(len(result) <= 64 << 20 and boot.pack(result, k, r, d) == result, "boot v2")
    check(k == kernel and d == dt and contents(r) == files, "изменены другие компоненты")
    check(result[64:576] == head[64:576] and result[608:2048] == source[608:2048],
          "аргументы и расширение заголовка")
    return result, image, files["init"][1], dt


if __name__ == "__main__":
    src, mod, out = map(Path, sys.argv[1:])
    blob, image, init, dt = make(src.read_bytes(), mod.read_bytes())
    out.mkdir()
    for name, data in (("fleur-v24-a.img", blob), ("Image", image), ("init", init),
                       ("miel.dtb", dt)):
        (out / name).write_bytes(data)
    print("V24_A", len(blob), digest(blob))
