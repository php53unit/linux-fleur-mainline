"""Расчёт границ EMI по локальным таблицам двух вариантов."""
from pathlib import Path
import struct
import sys
from stock145 import check, wifi

check(wifi, "wlanDownloadEMISection",
      "@12005c36 __request_region kalSetEmiMpuProtection __ioremap "
      "@b4000417 @8b1602e0 __memcpy_toio kalSetEmiMpuProtection __iounmap __release_region")
for variant in ("2", "2a"):
    path = Path(sys.argv[2]) / f"WIFI_RAM_CODE_soc2_2_{variant}_1.bin"
    data = path.read_bytes()
    if len(data) < 236 or data[-36:-31] != bytes((14, 0, 5, 2, 1)):
        raise SystemExit("V240_HEADER")
    entries = struct.iter_unpack("<16xIIB15x", data[-236:-36])
    spans = sorted((addr & 0xffffff, (addr & 0xffffff) + size)
                   for addr, size, flags in entries if flags & 0x80)
    if len(spans) != 2 or spans[0][1] > spans[1][0] or any(a == b for a, b in spans):
        raise SystemExit("V240_LAYOUT")
    print("V240_EMI", variant, *(f"{a:#x}..{b:#x}" for a, b in spans),
          "minimum", spans[-1][1])
