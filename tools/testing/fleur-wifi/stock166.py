"""Проверка начального значения callback в таблице soc2_1x1."""
import re
import subprocess
import sys
from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "halPrintHifDbgInfo", "@340004e8 @36000188 @f9400268 @f940e508 "
      "@b4000068 @aa1303e0 @d63f0100 @d65f03c0 @17fffe0c @17fffdc8 @17fffda4")


def objdump(*args):
    return subprocess.check_output(["aarch64-linux-gnu-objdump", *args, path], text=True)


symbol = re.search(r"^([0-9a-f]+)\s+g\s+O\s+\.data\s+([0-9a-f]+)\s+mt66xx_chip_info_soc2_1x1$",
                   objdump("-t"), re.M)
if not symbol or [int(x, 16) for x in symbol.groups()] != [0xac70, 0x200]:
    raise SystemExit("V166_TABLE")
slot = int(symbol[1], 16) + 456
words = objdump("-s", "-j", ".data", f"--start-address={slot}", f"--stop-address={slot+8}")
if not re.search(rf"^\s*{slot:x}\s+00000000 00000000\s", words, re.M):
    raise SystemExit("V166_DATA")
# В ELF нулевое слово может заполняться при загрузке. Сверяем и соседние ссылки.
relocs = objdump("-r", "-j", ".data")
for line in relocs.splitlines():
    if re.match(r"^[0-9a-f]+\s+R_", line) and slot <= int(line.split()[0], 16) < slot + 8:
        raise SystemExit("V166_RELOCATION")
for offset, target in ((0xac28, "soc2_1x1ShowHifInfo"), (0xae48, "soc2_1x1wlanCalDebugCmd"),
                       (0xae70, "mt66xx_chip_info_soc2_1x1")):
    if not re.search(rf"^{offset:016x}\s+R_AARCH64_ABS64\s+{target}$", relocs, re.M):
        raise SystemExit("V166_CONTROL " + target)
print(f"V166_SLOT .data+{slot:#x} initial=0 relocations=0")
