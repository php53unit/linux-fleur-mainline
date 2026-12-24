"""Проверка sleep protection, сброса HIF и памяти событий AXI без MMIO."""
import re
import subprocess
import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "asicPdmaConfig", "halWpdmaWaitIdle kalDevRegWrite @360000f4 halEnableSlpProt "
      "@aa1303e0 halHifRst @aa1303e0 halDisableSlpProt")
# Адрес результата чтения sp+4, проверяемый байт sp+6 соответствует биту 16.
check(wifi, "halEnableSlpProt", "@52882a81 kalDevRegRead @32000102 kalDevRegWrite "
      "@910013e2 kalDevRegRead @39401be8 @37000548 @1289c3f4 @31000694 @54000142 "
      "__const_udelay kalDevRegRead @39401be8 @3607fee8 glSetRstReason glResetTrigger")
check(wifi, "halDisableSlpProt", "@52882a81 kalDevRegRead @121f7902 kalDevRegWrite")
check(wifi, "halHifRst", "@f940cd08 @b4000088 @d63f0100 @52882001 @52800402 "
      "kalDevRegWrite @52882001 @52800602 kalDevRegWrite @f9400bf3 @a8c27bfd @d65f03c0")
check(wifi, "axiAllocRxDesc", "@grMem @f9000420 @f9000828 memset")
check(wifi, "axiAllocRxBuf", "@grMem @grMem @f9000a69 @f8008e80 memset")

# Нулевое поле в ELF само по себе недостаточно, проверяем также релокации.
def dump(option):
    return subprocess.check_output(["aarch64-linux-gnu-objdump", option, path], text=True)


symbol = re.search(r"^(\w+)\s+g\s+O\s+\.data\s+\w+\s+soc2_1x1_bus_info$", dump("-t"), re.M)
if not symbol:
    raise SystemExit("V136_BUS")
slot = int(symbol[1], 16) + 408
data = subprocess.check_output(["aarch64-linux-gnu-objcopy", "-O", "binary", "-j", ".data", path, "/dev/stdout"])
relocs = subprocess.check_output(["aarch64-linux-gnu-objdump", "-r", "-j", ".data", path], text=True)
if data[slot:slot+8] != bytes(8) or re.search(rf"^0*{slot:x}\s", relocs, re.M):
    raise SystemExit("V136_CALLBACK")
print(f"soc2_1x1_bus_info+408 .data+{slot:#x} hifRst=NULL")
