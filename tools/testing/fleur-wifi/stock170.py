"""Путь после получения владения в начальной конфигурации soc2_1x1."""
import re
from stock166 import check, objdump, relocs, wifi

check(wifi, "halSetDriverOwn", "@f9400009 @f9001fe9 @f940013a @390002ff @f800a2ff "
      "@34001108 @b9404908 @340010a8 @340001db @340000c8 @f940a108 @b4000068 "
      "@d63f0100 @f940b748 @b4000088 @f9400120 @d63f0100")
check(wifi, "asicCheckDummyReg", "@52881501 kalDevRegRead @b94007e8 @71003d1f @54000a21 "
      "@b900019f @b900017f @b900015f @b900013f @b900011f @52800021 "
      "halWpdmaGetRxDmaDoneCnt @34000260 @321f0129 @b8286a89 @2a1f03e1 "
      "halWpdmaGetRxDmaDoneCnt @34000260 @32000129 @b8286a89 @52881501 "
      "@52800262 kalDevRegWrite")
if not re.search(r"^0+8f20\s+g\s+O\s+\.data\s+0+1ba0\s+soc2_1x1_bus_info$",
                 objdump("-t"), re.M):
    raise SystemExit("V170_BUS")
for addr, name in ((0xac70, "soc2_1x1_bus_info"), (0x8f20 + 360, "asicCheckDummyReg")):
    if not re.search(rf"^{addr:016x}\s+R_AARCH64_ABS64\s+{name}$", relocs, re.M):
        raise SystemExit("V170_RELOC " + name)
# Проверяем значения до загрузки и отсутствие релокаций в обоих полях.
for addr, size in ((0xac70 + 72, 4), (0xac70 + 320, 8)):
    words = objdump("-s", "-j", ".data", f"--start-address={addr}", f"--stop-address={addr+size}")
    if not re.search(rf"^\s*{addr:x}\s+" + " ".join(["00000000"] * (size // 4)), words, re.M):
        raise SystemExit("V170_INITIAL")
    for match in re.finditer(r"^([0-9a-f]+)\s+R_", relocs, re.M):
        if addr <= int(match[1], 16) < addr + size:
            raise SystemExit("V170_REVIEW")
print("V170_SOC cr4=0 reinit=0 dummy=asicCheckDummyReg rx=1,0 write=0x13")
