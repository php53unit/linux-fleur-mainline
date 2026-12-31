"""Прямые переходы и абсолютные ссылки LastBus в проверенном Image."""
import struct

from stock129 import kernel
from stock162 import check

check(0x6e0260, 0xd65f03c0, 0xa9bb7bfd, 0xf9000bf9)
targets = {0x6dfb6c: [], 0x6dfb7c: [], 0x6e0264: []}
for index, (op,) in enumerate(struct.iter_unpack("<I", kernel)):
    if op & 0x7c000000 != 0x14000000:
        continue
    # Расширяем знак imm26 до умножения на размер инструкции.
    pc = index * 4
    dest = pc + ((op & 0x1ffffff) - (op & 0x2000000)) * 4
    if dest in targets:
        targets[dest].append(pc)

# Контрольная RELATIVE содержит адрес probe. Назначение таблицы неизвестно.
base = 0xffffff8008000000
if struct.unpack_from("<QQQ", kernel, 0x190fc28) != (base + 0x12ac2c0, 1027, base + 0x6dfb7c):
    raise SystemExit("V163_PROBE_RELA")
for entry, calls in targets.items():
    refs = kernel.count(struct.pack("<Q", base + entry))
    print(f"V163_ENTRY {entry:#x} direct={list(map(hex, calls))} abs64={refs}")
    if calls != ([0x1711e6c] if entry == 0x6dfb6c else []) or refs != int(entry == 0x6dfb7c):
        raise SystemExit("V163_REVIEW_REFERENCES")
