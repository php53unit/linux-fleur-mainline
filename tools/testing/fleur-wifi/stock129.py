"""Проверяем только опубликованные признаки конкретного boot.img. Образ не распаковываем на диск."""
from pathlib import Path
import hashlib
import struct
import sys
import zlib

if len(sys.argv) != 2:
    raise SystemExit("python3 stock129.py boot.img")
image = Path(sys.argv[1]).read_bytes()
digest = hashlib.sha256(image).hexdigest()
if digest != "2efabaa3246b9017c05a7f3b60f4c9bc24a9f92666a2744fa8101606cc0a2c6d":
    raise SystemExit("Неизвестный SHA-256 boot.img, результат v129 неприменим")
size = struct.unpack_from("<I", image, 8)[0]
page = struct.unpack_from("<I", image, 36)[0]
kernel = zlib.decompress(image[page:page+size], 31)
config = zlib.decompress(kernel.split(b"IKCFG_ST", 1)[1], 31).decode().splitlines()
print("fleur V14.0.6.0.TKERUXM boot.img SHA256", digest)
print("Image SHA256", hashlib.sha256(kernel).hexdigest())
print("Linux", kernel.split(b"Linux version ", 1)[1].split(b" ", 1)[0].decode())
for item in ("CONFIG_MACH_MT6781=y", 'CONFIG_MTK_PLATFORM="mt6785"',
             "CONFIG_MTK_COMBO_CHIP_CONSYS_6781=y", "CONFIG_MTK_SYSTRACKER_V2=y",
             "CONFIG_MTK_DEVAPC=y", "CONFIG_DEVAPC_MT6781=y",
             "CONFIG_MEDIATEK_EMI=y", "# CONFIG_MTK_EMI is not set",
             "# CONFIG_MTK_EMI_MPU is not set", "# CONFIG_MTK_EMI_BWL is not set"):
    if item not in config:
        raise SystemExit(item)
    print(item)
for marker in ("mediatek,bus_dbg-v2", "systracker_platform_hook_fault",
               "Systracker debug exception", "AR_TRACKER Timeout Entry", "AW_TRACKER Timeout Entry",
               "W_TRACK_DATA6", "W_TRACK_DATA_VALID", "write entry ~ 6", "Sys Tracker ISR"):
    if marker.encode() not in kernel:
        raise SystemExit(marker)
    print("marker", marker)
