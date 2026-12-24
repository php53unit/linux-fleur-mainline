import hashlib
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]) / "drivers/misc/mediatek"


def source(path, digest):
    data = (root / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(path)
    return data.decode()


dev = source("devapc/devapc-mt6781.c", "711e20c83b1db4bda68cdd4d713131a8d2b4a4469bf01227f41e65caa650417c")
emi = source("emi/mt6785/mpu_platform.h", "160ce01c92e5b723151b4a2cfc2bc9a40caa57c7d88266735adfa840ae727b46")
source("emi/submodule/mpu_v1.c", "aebfb07983c58bbd2b12ac354dce95d8cb56912bac7de94a4aaa4e90441fd964")

# DEVAPC оставляет последнее совпадение, EMI возвращает первое.
print("static const struct id151 top151[] = {")
table = dev.split("topaxi_mi0_id_to_master[] = {")[1].split("};")[0]
for line in table.strip().splitlines():
    bits = re.findall(r"[012]", line.split("{")[-1])
    if len(bits) != 14:
        raise SystemExit(line)
    mask = sum(1 << i for i, b in enumerate(bits) if b != "2")
    val = sum(1 << i for i, b in enumerate(bits) if b == "1")
    print(f'{{{mask}, {val}, {int("CONNSYS" in line)}}},')
print("};")
print("static const struct id151 emi151[] = {")
rows = re.findall(r'\.master = (\w+),\s*\.port = (\d+),\s*\.id_mask = (\w+),\s*\.id_val = (\w+)', emi)
if len(rows) != 120:
    raise SystemExit(len(rows))
for name, port, mask, val in reversed(rows):
    print(f'{{({mask} << 3) | 7, ({val} << 3) | {port}, {int(name.endswith("_CONNSYS"))}}},')
print("};")
