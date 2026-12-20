"""Проверка форматов и передачи полных слов LastBus в ядре v160."""
from stock129 import kernel
from stock160 import check

# В первом пути значение остаётся в w4 вплоть до snprintf.
check(0x6dfeac, 0xd00071d7)
check(0x6dfebc, 0x910b5ef7)
check(0x6dfedc, 0xb9400124, 0xd5033d9f, 0x2a0403e9, 0xca090129,
      0xb5000009, 0xaa1703e2, 0x2a1603e3, 0x9420c63d)
# В общем дампе w1 передаётся в printk без маскирования.
check(0x6e038c, 0x900071d5)
check(0x6e0398, 0x910eb2b5)
check(0x6e03ac, 0xb9400101, 0xd5033d9f, 0x2a0103e8, 0xca080108,
      0xb5000008, 0x97e7633e)
if not kernel.startswith(b"INFRA SNAPSHOT%d = %04x\n\0", 0x15192d7):
    raise SystemExit("V161_INFRA_FORMAT")
if not kernel.startswith(b"\x016%08x\n\0", 0x15183ac):
    raise SystemExit("V161_COMBINED_FORMAT")
print("V161_RAW width=32 infra=%04x combined=%08x")
