"""Сопоставление адресов и флагов по двум локальным таблицам v228."""
from pathlib import Path
import struct
import sys

profiles = []
for variant in ("2", "2a"):
    data = (Path(sys.argv[1]) / f"WIFI_RAM_CODE_soc2_2_{variant}_1.bin").read_bytes()
    if len(data) < 236 or data[-36:-31] != bytes((14, 0, 5, 2, 1)):
        raise SystemExit("V239_HEADER")
    profiles.append(list(struct.iter_unpack("<16xI4xB15x", data[-236:-36])))
if profiles[0] != profiles[1]:
    raise SystemExit("V239_PROFILE")
for addr, flags in profiles[0]:
    print(f"{addr:#010x} {flags:#04x}")
