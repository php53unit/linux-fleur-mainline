"""Сопоставляем таблицу AXI и ресурс Wi-Fi после применения DTBO Xiaomi."""
import hashlib
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from stock131 import check, module


def image(path, digest):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("V133_SHA256")
    print("SHA256", digest)
    return data


def output(*args):
    return subprocess.check_output(args)


path, boot_path, dtbo_path = sys.argv[1:]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "mtk_axi_probe", "of_find_compatible_node of_address_to_resource of_iomap")
check(wifi, "kalDevRegRead", "halChipToStaticMapBusAddr")
check(wifi, "halChipToStaticMapBusAddr", "@6b01019f @54fffee3 @4b090029 @0b080128")
check(wifi, "wlanAdapterStop", "kalIsResetting @fgIsBusAccessFailed @35000168 kalIsCardRemoved halHifPowerOffWifi")
check(wifi, "halHifPowerOffWifi", "wlanSendNicPowerCtrlCmd wlanCheckWifiFunc")
check(wifi, "wlanCheckWifiFunc", "kalDevRegRead @0a090354 @6b1a029f @540003a1 @blr @350002a8 @blr @6b1a029f @54000421")

symbols = output("aarch64-linux-gnu-objdump", "-t", path).decode()
match = re.search(r"^(\w+)\s+g\s+O\s+\.data\s+(\w+)\s+soc2_1x1_bus2chip_cr_mapping$", symbols, re.M)
if not match:
    raise SystemExit("V133_TABLE")
start, size = (int(x, 16) for x in match.groups())
data = output("aarch64-linux-gnu-objcopy", "-O", "binary", "-j", ".data", path, "/dev/stdout")
table = list(struct.iter_unpack("<III", data[start:start+size]))

boot = image(boot_path, "2efabaa3246b9017c05a7f3b60f4c9bc24a9f92666a2744fa8101606cc0a2c6d")
dtbo = image(dtbo_path, "177788fde7a2db90644cde9fed1a5326fc3291f9ff27b67d9bcef31dbee47fbd")
with tempfile.TemporaryDirectory() as tmp:
    base, overlay, merged = (Path(tmp)/name for name in ("base", "overlay", "merged"))
    # Смещения относятся только к проверенной паре образов V14.0.6.0.TKERUXM.
    base.write_bytes(boot[0x1db5840:0x1db5840+133390])
    overlay.write_bytes(dtbo[64:64+0x110aa])
    subprocess.run(["fdtoverlay", "-i", base, "-o", merged, overlay], check=True)
    node = "/wifi@18000000"
    for tree in (base, merged):
        if output("fdtget", tree, node, "compatible").strip() != b"mediatek,wifi":
            raise SystemExit("V133_NODE")
        reg = output("fdtget", "-tx", tree, node, "reg").split()
        if [int(x, 16) for x in reg] != [0, 0x18000000, 0, 0x100000]:
            raise SystemExit("V133_REG")
        print(tree.name, node, "reg=18000000 size=100000")

for addr, expected in [(0x81021140, 0xc1140), (0x81030000, 0xa3000)]:
    # Важен порядок записей при совпадении граничных адресов.
    chip, bus, length = next(row for row in table if row[0] <= addr <= row[0]+row[2])
    offset = bus + addr - chip
    if offset != expected or addr + 4 > chip + length:
        raise SystemExit("V133_OFFSET")
    print(f"chip={addr:x} origin={chip:x} bus={bus:x} range={length:x} AP={0x18000000+offset:x}")
