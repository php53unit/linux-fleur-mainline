# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
old = root / "slot-b-v19-wifi/src"
emi = root / "slot-b-v44-wifi/src/emi"
model = (emi / "model.h").read_text()
boot = (emi / "boot.h").read_text()
cycle = (emi / "cycle.h").read_text()
policy = (old / "emi/miel-policy.h").read_text()
if policy != (emi / "miel-policy.h").read_text():
    raise SystemExit("policy")
for filename, marker in (
    ("check/port-emi.py", "return miel_protect(18, base, size);"),
    ("emi/miel-request.h", "if (!ret && id == 18)\n\t\tret = mtk_emimpu_lock_region(&region, MTK_EMIMPU_LOCK);"),
    ("emi/miel-policy.h", "tx.apc = !g && r->lock ? BIT(31) : 0;"),
):
    if marker not in (old / filename).read_text():
        raise SystemExit(filename)
board = (root / "slot-b-v39-wifi/checks/board.log").read_text()
if "wifi=0x00000000be000000 size=0x0000000000600000" not in board:
    raise SystemExit("wifi pool")
for n in (18, 27, 29):
    if board.count(f"region={n} sa=0x0 ea=0x0 apc0=0x00000000 apc1=0x00000000") != 1:
        raise SystemExit("snapshot")
if "(m->live.empty & BIT(WIFI)) || admit(m, &e->proof)" not in cycle:
    raise SystemExit("cycle")
# Берём только структуры и проверку допуска. Не включаем операции записи.
s = model[model.index("enum target"):model.index("struct trial {")]
s += model[model.index("static struct words policy("):model.index("/* Образец ненулевой")]
s += boot[boot.index("struct witness {"):boot.index("static int boot_chain")]
s += boot[boot.index("static int admit("):].split("#endif")[0]
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print(re.sub(r'\b(target|policy|operation|phase|fault|words|state|ram|witness|admit|visible_lock)\b', r'\g<1>256', s).rstrip())
