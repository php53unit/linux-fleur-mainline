#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Адаптировать копию исходников внешних модулей для слота A."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("external", type=Path)
a = p.parse_args()
paths = [a.external / name for name in (
    "emi/slot-b.h", "conn/slot-b.h", "sspm/slot-b.h", "consys/slot-b.h",
    "v378/slot-b.h", "v390/slot-b.h", "v391/slot-b.h", "spm/reader.h")]
changes = []
for path in paths:
    data = path.read_bytes()
    old = b"androidboot.slot_suffix=_b"
    if data.count(old) != 1:
        raise ValueError(f"Неожиданный исходник {path}")
    changes.append((path, data.replace(old, b"androidboot.slot_suffix=_a")))
path = a.external / "pwrap/auxout.h"
data = path.read_bytes()
if data.count(b'"_b", 2') != 1:
    raise ValueError(f"Неожиданный исходник {path}")
changes.append((path, data.replace(b'"_b", 2', b'"_a", 2')))
for path, data in changes:
    path.write_bytes(data)

# На A исходный узел UFS отключён, а проверенный поставщик создаёт узел в /soc.
header = Path(__file__).with_name("ufs-a.h")
target = a.external / "ufs-a.h"
if target.exists():
    raise ValueError(f"Заголовок уже существует {target}")
boards = [a.external / name / "board.h" for name in
          ("pwrap", "sspm", "conn", "v378", "v390", "v391", "spm")]
old = b'disabled("/ufshci@11270000")'
updates = []
for path in boards:
    data = path.read_bytes()
    if data.count(old) != 1:
        raise ValueError(f"Неожиданный исходник {path}")
    updates.append((path, data.replace(b"#include <linux/of.h>",
        b'#include <linux/of.h>\n#include "../ufs-a.h"').replace(old, b"miel_ufs_a()")))
path = a.external / "cpu/divider.h"
data = path.read_bytes()
old = b'!disabled("/ufshci@11270000", 0, 0)'
if data.count(old) != 1:
    raise ValueError(f"Неожиданный исходник {path}")
updates.append((path, data.replace(b"#include <linux/of.h>",
    b'#include <linux/of.h>\n#include "../ufs-a.h"').replace(old, b"!miel_ufs_a()")))
target.write_bytes(header.read_bytes())
for path, data in updates:
    path.write_bytes(data)

# Владелец Wi-Fi должен содержать транспорт Bluetooth и его параметры.
conn = a.external / "conn"
lab = Path(__file__).resolve().parents[2]
source = lab / "fleur-bluetooth"
for name in ("bt411.inc", "stp411.h"):
    (conn / name).write_bytes((source / name).read_bytes())
(conn / "owner407.inc").write_bytes((lab / "fleur-wifi/owner407.inc").read_bytes())
makefile = conn / "Makefile"
data = makefile.read_bytes()
if b"-DMIEL410" not in data:
    raise ValueError("Нет поддержки MIEL410")
if b"-DMIEL411" not in data:
    makefile.write_bytes(data + b"\nccflags-y += -DMIEL411\n")
