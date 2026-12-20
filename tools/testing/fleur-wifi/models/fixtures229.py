"""Нулевые буферы с синтетическими таблицами по размерам из v228."""
from pathlib import Path
import struct

for line in Path("checks/stock228.txt").read_text(encoding="utf-8").splitlines():
    _, variant, *values = line.split()
    size, *lengths, gap = map(int, values)
    if variant not in ("2", "2a") or len(lengths) != 5 or not 236 <= size <= 700000:
        raise ValueError("V229_PROFILE")
    if gap != 140 or sum(lengths) + gap + 236 != size:
        raise ValueError("V229_SIZE")
    data = bytearray(size)
    struct.pack_into("5B", data, -36, 14, 0, 5, 2, 1)
    for i, length in enumerate(lengths):
        struct.pack_into("<I", data, -236 + 40 * i + 20, length)
    Path("build/layout-" + variant).write_bytes(data)
    if variant == "2":
        shifted = data.copy()
        struct.pack_into("<I", shifted, -216, lengths[0] + 4)
        struct.pack_into("<I", shifted, -176, lengths[1] - 4)
        Path("build/layout-shift").write_bytes(shifted)
        struct.pack_into("<I", data, -56, size)
        Path("build/layout-bad").write_bytes(data)
