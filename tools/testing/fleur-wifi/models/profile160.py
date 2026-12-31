"""Извлекаем параметры LastBus MT6781 и условия выбора дампа."""
import hashlib
import re
import sys
from pathlib import Path

path = Path(sys.argv[1]) / "drivers/misc/mediatek/debug_latch/lastbus/mt6781/plat_lastbus.c"
data = path.read_bytes()
if hashlib.sha256(data).hexdigest() != "bc69f1bf1f835a8b254e56fb34212124119c186b07b8927ef56977df49647114":
    raise SystemExit(path)
source = data.decode()
for field in ("num_infrasys_mon", "bus_infra_ctrl", "bus_infra_snapshot"):
    value = re.search(r"\." + field + r"\s*=\s*(\w+)", source)[1]
    print(f"#define LB160_{field.upper()} {value}")
print("static bool dump160(u32 ctrl, u32 peri, bool combined) {")
for func, args in (("lastbus_timeout_dump", "infra | peri"), ("infra_dump", "ctrl & 0x1")):
    body = source.split("int " + func + "(", 1)[1].split("\n}", 1)[0]
    if f"if ({args})" not in body:
        raise SystemExit(func)
print("return combined ? ((ctrl & 1) | (peri & 1)) : (ctrl & 1); }")
