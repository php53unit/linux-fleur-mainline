"""Проверка результата LPCTL и программного признака FW OWN в модуле Xiaomi."""
import re
from stock170 import check, relocs, wifi

for offset, handler in ((312, "asicLowPowerOwnSet"), (352, "asicSetDummyReg")):
    if not re.search(rf"^{0x8f20 + offset:016x}\s+R_AARCH64_ABS64\s+{handler}$", relocs, re.M):
        raise SystemExit("V176_RELOC " + handler)
check(wifi, "asicLowPowerOwnSet", "@aa0103f3 @b90007ff @528e0001 @52800022 kalDevRegWrite "
      "@14000005 @910013e2 @528e0001 kalDevRegRead @394013e8 @12000108 @39000268")
check(wifi, "kalDevRegRead", "@b90002a8 @529fddb7 @72bbd5b7 @6b17011f")
check(wifi, "halSetFWOwn", "@340009a9 @350008e9 @54000880 @528f3c89 @72a000c9 "
      "@8b090116 @394002c8 @350000e8 nicProcessIST @52800268 @72b80028 @6b08001f "
      "@540004e1 @72001e9f @54000080 @390002a8 @14000033 @f940b308 @d63f0100 "
      "@910013e1 @f9409d08 @d63f0100 @390006a8 @390022df @36280408 @394013e3 kalPrintLog")
# От возврата из callback до обновления флагов нет условного перехода.
ops = [int(op, 16) for pc, op in re.findall(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s", wifi, re.M)
       if 0xe5f20 <= int(pc, 16) <= 0xe5f38]
if ops != [0xd63f0100, 0xd2800009, 0xf2a00009, 0x52800028, 0xf2c00009, 0x390006a8, 0x390022df]:
    raise SystemExit("V176_FLAGS")
print("V176_FW LPCTL=0x7000 write=1 read_mask=1 fw_flag=1 backup=0")
