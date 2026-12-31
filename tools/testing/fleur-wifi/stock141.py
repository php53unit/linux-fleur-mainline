"""Сверяем регистры RX и управление PDMA в штатном ELF Xiaomi."""
import re
import struct
import subprocess
import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "halWpdmaInitRxRing", "@f940dea9 @b4000189 @b9406aa8 @531c6ee9 @b94072aa "
      "@b94076aa @b9407aaa @51000508 kalDevRegWrite kalDevRegWrite kalDevRegWrite "
      "@f940bea8 @d63f0100")
check(wifi, "asicPdmaRxRingExtCtrl", "@b940142c @12000d82 @b9406d6b @0b080961 kalDevRegWrite")
check(wifi, "asicPdmaConfig", "@52884101 kalDevRegRead @528006a9 @b9403ac9 @7100813f "
      "@2a096908 @128000a9 @0a090102 @52884101 kalDevRegWrite halWpdmaWaitIdle "
      "@52884181 @12800002 kalDevRegWrite")

symbols = subprocess.check_output(["aarch64-linux-gnu-nm", path], text=True)
match = re.search(r"^(\w+) D soc2_1x1_bus_info$", symbols, re.M)
if not match:
    raise SystemExit("V141_BUS")
bus = int(match[1], 16)
relocs = subprocess.check_output(["aarch64-linux-gnu-objdump", "-r", "-j", ".data", path], text=True)
data = subprocess.check_output(["aarch64-linux-gnu-objcopy", "-O", "binary", "-j", ".data", path, "/dev/stdout"])
# Указатель переопределения адресов пуст, расширение базы подключено.
if data[bus+440:bus+448] != bytes(8) or re.search(rf"^0*{bus+440:x}\s", relocs, re.M):
    raise SystemExit("V141_OVERRIDE")
for off, name in ((240, "asicPdmaConfig"), (376, "asicPdmaRxRingExtCtrl")):
    if not re.search(rf"^0*{bus+off:x}\s+R_AARCH64_ABS64\s+{name}$", relocs, re.M):
        raise SystemExit(name)
fields = struct.unpack_from("<5I", data, bus+104)
if fields != (0x4400, 0x4580, 0x4408, 0x440c, 0x4404) or struct.unpack_from("<I", data, bus+56)[0] != 36:
    raise SystemExit("V141_LAYOUT")
for name, base in zip(("BASE", "EXT", "CIDX", "DIDX", "CNT"), fields):
    print(f"{name} RX0={base:#x} RX1={base + (4 if name == 'EXT' else 16):#x}")
