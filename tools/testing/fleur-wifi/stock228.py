"""Сверка размеров областей двух штатных файлов без выгрузки их содержимого."""
from pathlib import Path
import struct
import sys

for variant in ("2", "2a"):
    path = Path(sys.argv[1]) / f"WIFI_RAM_CODE_soc2_2_{variant}_1.bin"
    data = path.read_bytes()
    if len(data) < 236 or data[-36:-31] != bytes((14, 0, 5, 2, 1)):
        raise SystemExit("V228_HEADER")
    lengths = [row[0] for row in struct.iter_unpack("<20xI16x", data[-236:-36])]
    gap = len(data) - 236 - sum(lengths)
    if not all(lengths) or gap != 140:
        raise SystemExit("V228_LENGTH")
    print("V228_LAYOUT", variant, len(data), *lengths, gap)
