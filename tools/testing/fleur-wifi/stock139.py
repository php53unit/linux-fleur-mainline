"""Сверяем границы grMem с инструкциями и таблицами штатного WLAN Xiaomi."""
import re
import struct
import subprocess
import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "mtk_axi_probe", "@9ad62138 @ea08031f dma_alloc_from_dev_coherent "
      "@b5fffb88 @a9000268 @f9000a69 kalSetDrvEmiMpuProtection @aa1f03f5 @11400908 @f10016bf "
      "@71000abf @710006bf @b9402108 @350000c8 @b9402508 @34fffe08 @54fffc08 "
      "@11400948 @54000269 @1104010a @54000229 @11400508 @f10802bf "
      "@1124c108 @f10802bf @113c0108 @f10042bf @f11802bf @b9405109 @11187129 "
      "@1200092a @1a8a03ea @54fffca8")
check(wifi, "halWpdmaAllocRing", "@b94022c8 @34000128 @b94026c8 @34000128 "
      "@52804002 @52800203 @52812604 halWpdmaAllocRxRing "
      "@52800021 @52800202 @52800203 @5281e004 halWpdmaAllocRxRing")

symbols = subprocess.check_output(["aarch64-linux-gnu-nm", "-S", path], text=True)
relocs = subprocess.check_output(["aarch64-linux-gnu-objdump", "-r", "-j", ".data", path], text=True)
data = subprocess.check_output(["aarch64-linux-gnu-objcopy", "-O", "binary", "-j", ".data", path, "/dev/stdout"])
entries = {name: (int(addr, 16), int(size, 16)) for addr, size, name in
           re.findall(r"^(\w+) (\w+) [DB] (\w+)$", symbols, re.M)}
bus = entries["soc2_1x1_bus_info"][0]
chip = entries["mt66xx_chip_info_soc2_1x1"][0]
if not re.search(rf"^0*{chip:x}\s+R_AARCH64_ABS64\s+soc2_1x1_bus_info$", relocs, re.M):
    raise SystemExit("V139_BUS")
# В ELF цикл пропускает TX 1 и 2 по отдельным условиям. В MiCode цикл без них.
tx1, tx2 = struct.unpack_from("<II", data, bus + 32)
append, = struct.unpack_from("<I", data, chip + 80)
if (tx1, tx2, append, entries["grMem"][1]) != (1, 0, 32, 0xa190):
    raise SystemExit("V139_LAYOUT")
print(f"grMem metadata=0xa190 tx1={tx1} tx2={tx2} append={append}")
offset = 0
for label, count, size in [
    ("TXD", 3 + bool(tx1) + bool(tx2), 8192), ("RXD0", 1, 8192), ("RXD1", 1, 256),
    ("CMD", 512, 4096), ("DATA", 512, 2352), ("EVENT", 16, 3840), ("MSDU", 1536, 0x61c + append)
]:
    stride = (size + 7) & ~7
    end = offset + count * stride
    print(f"{label} {count} x {stride} [{offset:#x},{end:#x})")
    offset = end
print(f"6MiB remaining={0x600000-offset}")
