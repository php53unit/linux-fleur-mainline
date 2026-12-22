#!/usr/bin/env python3
"""Сверить DSC-регистры с PPS обеих панелей Fleur."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def word(data, offset):
    return int.from_bytes(data[offset:offset + 2], "big")


def registers(pps):
    if len(pps) != 89:
        raise ValueError(f"Неожиданная длина PPS: {len(pps)}")
    bpc = pps[3] >> 4
    depth = pps[3] & 15
    bpp = ((pps[4] & 3) << 8) | pps[5]
    regs = [
        depth | bpc << 4 | bpp << 8 | ((pps[4] >> 4) & 1) << 18 |
        ((pps[4] >> 5) & 1) << 19,
        word(pps, 16) | word(pps, 18) << 16,
        pps[21] | word(pps, 22) << 16,
        word(pps, 24) | pps[27] << 16,
        word(pps, 28) | word(pps, 30) << 16,
        word(pps, 32) | word(pps, 34) << 16,
        pps[36] | pps[37] << 8 | word(pps, 38) << 16,
        pps[40] | pps[41] << 8 | pps[42] << 16 | pps[43] << 24,
    ]
    for start in (44, 48, 52):
        regs.append(int.from_bytes(pps[start:start + 4], "little"))
    regs.append(int.from_bytes(pps[56:58], "little"))
    ranges = []
    for offset in range(58, 88, 2):
        value = word(pps, offset)
        ranges.append(((value >> 11) & 31) | ((value >> 6) & 31) << 5 |
                      (value & 63) << 10)
    for i in range(0, 14, 2):
        regs.append(ranges[i] | ranges[i + 1] << 16)
    regs.append(ranges[14])
    return regs


def main():
    panel = (ROOT / "drivers/gpu/drm/panel/panel-xiaomi-fleur.c").read_text()
    driver = (ROOT / "drivers/gpu/drm/mediatek/mtk_ddp_comp.c").read_text()
    commands = re.findall(
        r"mipi_dsi_dcs_write_seq_multi\((?:&dsi_ctx|dsi_ctx), 0x9E,(.*?)\);",
        panel, re.S)
    if len(commands) != 2:
        raise ValueError("Ожидались PPS двух панелей")
    table = re.search(r"static const u32 pps\[\] = \{(.*?)\};", driver, re.S)
    expected = [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]+", table[1])]
    for command in commands:
        pps = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]+)", command))
        actual = registers(pps)
        if actual != expected:
            for i, (a, b) in enumerate(zip(actual, expected)):
                if a != b:
                    print(f"PPS{i}: панель {a:08x}, драйвер {b:08x}")
            raise ValueError("PPS панели и компрессора различаются")
        if (word(pps, 6), word(pps, 8), word(pps, 10), word(pps, 12)) != (2400, 1080, 40, 540):
            raise ValueError("Неверная геометрия DSC")
    print("PPS обеих панелей совпадает с регистрами DSC")


if __name__ == "__main__":
    main()
