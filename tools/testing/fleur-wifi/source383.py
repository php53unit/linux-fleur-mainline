"""Сверка владельцев бит защиты и статусов питания MT6781 для v383."""
from hashlib import sha256
from pathlib import Path
import re
import sys

from lk355 import require

path = Path(sys.argv[1])
if path.is_dir():
    path = path / "drivers/clk/mediatek/clk-mt6781-pg.c"
raw = path.read_bytes()
require(sha256(raw).hexdigest() == "3f04f9a849615d2494c8e0a19d03f2423a00cc4951caa3a990c73b8bd148e9a2",
        "clk-mt6781-pg.c")
src = raw.decode("utf-8")

# Маска может занимать несколько строк с продолжением обратной косой чертой.
masks = {}
for name, expr in re.findall(r"^#define\s+(\w+)\s+(.*?)(?=\n#define |\n\n)", src, re.M | re.S):
    bits = [int(x) for x in re.findall(r"\(0x1 << (\d+)\)", expr)]
    if bits:
        masks[name] = sum(1 << bit for bit in bits)


def owner_map():
    owners = {}
    for domain, body in re.findall(r"int spm_mtcmos_ctrl_(\w+)\(int state\)\n\{(.*?)\n\}", src, re.S):
        for reg, name in re.findall(r"spm_write\((INFRA_TOPAXI_PROTECTEN(?:_1)?_(?:SET|CLR)), (\w+)\);",
                                    body):
            if not reg.endswith("_SET") or "ACK" in name:
                continue
            bank = 1 if "_1_" in reg else 0
            mask = masks[name]
            for bit in range(32):
                if mask & (1 << bit):
                    owners.setdefault((bank, bit), set()).add(domain)
    return owners


owners = owner_map()
# Бит определяется парой банк+позиция: одинаковые позиции в 0x220 и 0x250 —
# разные линии. У всех доменов проверенного драйвера пара владельцев одна.
require(all(len(names) == 1 for names in owners.values()), "shared protection bit")
for key, domain in (((1, 18), "conn"), ((0, 14), "conn"), ((0, 13), "conn"), ((0, 16), "conn"),
                    ((1, 16), "ipe"), ((1, 13), "cam"), ((1, 14), "cam")):
    require(owners.get(key) == {domain}, key)

pwr = {name: bit for name, bit in re.findall(
    r"^#define\s+(\w+)_PWR_STA_MASK\s+\(0x1 << (\d+)\)", src, re.M)}
expected = {"MD1": "0", "CONN": "1", "ISP": "13", "ISP2": "14", "IPE": "15",
            "VDE": "16", "VEN": "18", "DIS": "21", "CAM": "23"}
for name, bit in expected.items():
    require(pwr.get(name) == bit, name)

print("V383_SOURCE_OK conn=1:18,0:14,0:13,0:16 shared=0 "
      "pwr=md1:0,conn:1,dis:21,cam:23,ipe:15")
