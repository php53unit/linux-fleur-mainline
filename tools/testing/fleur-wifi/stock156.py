"""Проверка перехода от сброса к включению для штатного Image v129."""
from stock155 import check

# На стандартном пути за DSB следует прямой вызов без опроса бита 6.
check(0x6adf20, 0x32090108, 0xb9000128, 0xd5033f9f, 0x94000226)
check(0x6ae4c0, 0x32090129, 0xb9000109, 0xd5033f9f, 0xd65f03c0)
check(0x6ae7d4, 0xf9419908, 0xb4000068, 0xd63f0100, 0x14000039)
print("V156_INIT TIMEOUT_CLR DSB_SY CALL_ENABLE callback_optional=1")

# Множитель и запись таймеров по смещениям 4 и 8 в ветке без callback.
for offset in (0x6ae800, 0x6ae838):
    check(offset, 0x52881e29, 0x1b097d00)
check(0x6ae818, 0x91001108, 0xb9000100)
check(0x6ae854, 0x91002108, 0xb9000100)
check(0x6ae8b8, 0x32130108, 0xb9000148, 0xd5033f9f)
print("V156_ENABLE ticks_per_ms=16625 timers=4,8 halt=0x2000")
