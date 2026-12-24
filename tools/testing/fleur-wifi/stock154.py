"""Проверка циклов SysTracker в том же образе, что и v129."""
import struct

from stock129 import kernel


def word(offset, expected):
    if struct.unpack_from("<I", kernel, offset)[0] != expected:
        raise SystemExit(f"V154_IMAGE {offset:#x}")


# Общий снимок. x10 идёт от 0x100 до 0x140, AW начинается на 0x100 выше.
word(0x6ae2a8, 0x97ffff91)
word(0x6ae138, 0x5280200a)
word(0x6ae1bc, 0x9104018c)
word(0x6ae1e0, 0x9104118c)
word(0x6ae200, 0x9100214a)
word(0x6ae204, 0xf105015f)
word(0x6ae230, 0x54fff881)
first = struct.unpack_from("<I", kernel, 0x6ae138)[0] >> 5 & 0xffff
end = struct.unpack_from("<I", kernel, 0x6ae204)[0] >> 10 & 0xfff
print("V154_SAVE", (end - first) // 8)

# При тайм-ауте проверяются биты 9 и 21. Индекс x19 начинается с нуля.
word(0x6af348, 0x52804009)
word(0x6af34c, 0x72a00409)
word(0x6af350, 0x6a09011f)
word(0x6af354, 0x54000800)
word(0x6af364, 0xaa1f03f3)
word(0x6af368, 0x52804017)
word(0x6af36c, 0x52805018)
word(0x6af3e4, 0x91000673)
word(0x6af3e8, 0x910022f7)
word(0x6af3ec, 0xf100827f)
word(0x6af3f0, 0x91001318)
word(0x6af3f4, 0x54fffc21)
print("V154_TIMEOUT", struct.unpack_from("<I", kernel, 0x6af3ec)[0] >> 10 & 0xfff)

# Установка HALT_ON_EN непосредственно перед записью и DSB SY.
for offset, store in ((0x6ae6b4, 0xb9000128), (0x6ae7ac, 0xb9000148), (0x6ae8b8, 0xb9000148)):
    word(offset, 0x32130108)
    word(offset + 4, store)
    word(offset + 8, 0xd5033f9f)
print("V154_HALT_ON_EN 0x2000 sites=3")
