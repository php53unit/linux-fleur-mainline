"""Нулевые буферы с синтетическими таблицами по размерам из v228."""
from pathlib import Path
import struct

profile = [tuple(int(x, 0) for x in row.split())
           for row in Path("checks/stock239.txt").read_text(encoding="utf-8").splitlines()]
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
        addr, flags = profile[i]
        struct.pack_into("<IIB", data, -236 + 40 * i + 16, addr, length, flags)
    Path("build/layout-" + variant).write_bytes(data)
    if variant == "2":
        # Меняем один байт адреса или флаг EMI, сохраняя длины секций.
        for name, offset, mask in (("addr", 16, 4), ("flags", 4 * 40 + 24, 128)):
            changed = data.copy()
            changed[-236 + offset] ^= mask
            Path("build/layout-" + name).write_bytes(changed)
        shifted = data.copy()
        struct.pack_into("<I", shifted, -216, lengths[0] + 4)
        struct.pack_into("<I", shifted, -176, lengths[1] - 4)
        Path("build/layout-shift").write_bytes(shifted)
        struct.pack_into("<I", data, -56, size)
        Path("build/layout-bad").write_bytes(data)
