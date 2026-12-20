"""Сверка путей инициализации, IRQ и сброса в образе v129."""
import struct

from stock129 import kernel


def check(offset, *expected):
    if struct.unpack_from(f"<{len(expected)}I", kernel, offset) != expected:
        raise SystemExit(f"V155_IMAGE {offset:#x}")


# Сохранение до инициализации и резервная ветвь сброса без callback.
check(0x6ade6c, 0x940000a0)
check(0x6ade78, 0x5280fa08)
check(0x6ade98, 0xf2c00c8a)
check(0x6adea4, 0xb4000068, 0xd63f0100, 0x14000020)
check(0x6aded0, 0x32100108)
check(0x6adef8, 0x32190108)
check(0x6adf20, 0x32090108, 0xb9000128, 0xd5033f9f)
print("V155_INIT save timeout_ms=100,2000")

# Обработчик сохраняет снимок, затем читает текущий статус и очищает IRQ.
check(0x6ae2a8, 0x97ffff91)
check(0x6ae2c0, 0xb9400133)
check(0x6ae2dc, 0x32190269, 0xb9000109, 0xd5033f9f)
check(0x6ae300, 0x52802008, 0x72a00208, 0x6a08027f)
check(0x6ae31c, 0x52804008, 0x72a00408, 0x6a08027f)
print("V155_IRQ AR=0x100100 AW=0x200200")

check(0x6ae470, 0x32100129, 0xb9000149)
check(0x6ae480, 0xb9400129)
check(0x6ae498, 0x32190129, 0xb9000149)
check(0x6ae4a8, 0xb9400129)
check(0x6ae4c0, 0x32090129, 0xb9000109, 0xd5033f9f)
print("V155_RESET SW_RST IRQ_CLR TIMEOUT_CLR DSB_SY")
