"""Извлекаем операции TOPRGU из проверенного дерева сборки ядра."""
from hashlib import sha256
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]) / "source"
raw = (root / "drivers/watchdog/mtk_wdt.c").read_bytes()
if sha256(raw).hexdigest() != "a1eeb13375e5c3996d8eac615f460a9be4e45df425cf21fe6a80c50a7b723b82":
    raise SystemExit("unexpected mtk_wdt.c")
src = raw.decode("utf-8")
ids = (root / "include/dt-bindings/reset/mediatek,mt6785-resets.h").read_text()
line = re.search(r"^#define MT6785_TOPRGU_CONN_MCU_RST\s+12$", ids, re.M)
if not line:
    raise SystemExit("unexpected reset id")
parts = [line.group(), *re.findall(r"^#define WDT_SWSYS\w+\s+0x\w+$", src, re.M)]
for name in ("toprgu_reset_sw_en_unlocked", "toprgu_reset_update",
             "toprgu_reset_assert", "toprgu_reset_deassert", "toprgu_conn_status"):
    start = re.search(r"^static (?:void|int) " + name + r"[(]", src, re.M).start()
    parts.append(src[start:src.index("\n}", start) + 2])
Path("reset336.inc").write_text("\n".join(parts) + "\n", encoding="utf-8")
