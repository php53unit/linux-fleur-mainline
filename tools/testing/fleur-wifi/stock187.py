"""Путь EOI при отключённой линии в handle_fasteoi_irq Xiaomi."""
from stock186 import check, relative

# +80 от irq_chip соответствует +72 от поля имени.
relative(0x1c1ec58 + 3 * 24, 0x1d479d8 + 80, 0x46c614)
relative(0x1c1ed18 + 3 * 24, 0x1d47ae8 + 80, 0x46ccf4)
check(0xc3048, 0xf9403aaa, 0xf9401ea8, 0x12187529, 0xb9007ea9,
      0xb40008aa, 0x3940090a, 0x3700086a)
# Установка pending и переход к проверке EOI для уже маскированной линии.
check(0xc316c, 0x32170129, 0xb9007ea9, 0x39400908, 0x370ff5a8)
check(0xc302c, 0x394422c8, 0x360806c8)
check(0xc3108, 0xf9402ac8, 0xaa1403e0, 0xd63f0100)
print("V187_MASKED pending=0x200 flags=0x15 bit1=0 eoi_offset=80")
