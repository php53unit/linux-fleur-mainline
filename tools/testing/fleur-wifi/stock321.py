"""Сверка локального образа MIUI. В отчёт попадают только результаты проверок."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

path = Path(sys.argv[1])
if sha256(path.read_bytes()).hexdigest() != "30578d8c95463e5f913e7736cd19843c1417cb96b449dc297eae168a0d6de783":
    raise SystemExit("unexpected tee.img")
text = subprocess.check_output([
    "aarch64-linux-gnu-objdump", "-b", "binary", "-maarch64", "-D",
    "--start-address=0xce1c", "--stop-address=0xd010", str(path)
], text=True)
ops = {}
for line in text.splitlines():
    match = re.match(r"\s*([0-9a-f]+):\s+[0-9a-f]+\s+(.+)", line)
    if match:
        ops[int(match[1], 16)] = " ".join(match[2].split("//")[0].split())

# Проверяем только идентифицированный путь SET и отдельное чтение слова.
for pc, op in {
    0xcf50: "b 0xce1c", 0xce1c: "lsr w6, w0, #24",
    0xce28: "lsr w5, w1, #24", 0xce44: "mov w7, w6",
    0xce50: "ldrb w8, [x3, x7]", 0xce54: "cmp w8, #0x1",
    0xce58: "b.eq 0xced8", 0xce5c: "cbnz w5, 0xce6c",
    0xce60: "tbz w2, #31, 0xce6c", 0xce64: "mov w0, #0x1",
    0xce68: "strb w0, [x3, x7]", 0xcec4: "and w2, w2, #0xffffff",
    0xced4: "str w2, [x3]", 0xd000: "ldr w0, [x1]",
}.items():
    if ops.get(pc) != op:
        raise SystemExit(f"unexpected instruction at {pc:x}")
print("V321_STOCK separate_region_flag=1 apc_bits=24 read_word=1")

if sys.argv[2:] in (["322"], ["323"], ["324"], ["325"], ["326"], ["327"], ["328"], ["329"], ["330"], ["331"], ["332"], ["333"], ["334"], ["335"], ["336"], ["337"], ["338"], ["339"], ["340"], ["341"], ["342"], ["343"]):
    # Для READ=2 обе проверки равенства ложны, ненулевой код возвращается в w0.
    for pc, op in {
        0xcee0: "cmp w0, #0x4", 0xcef4: "b.eq 0xcf08",
        0xcef8: "cmp w0, #0x5", 0xcefc: "b.eq 0xcf14",
        0xcf00: "cbnz w0, 0xcf54", 0xcf54: "mov w0, w0",
        0xcf58: "ldp x19, x20, [sp, #16]",
        0xcf5c: "ldp x29, x30, [sp], #48", 0xcf60: "ret",
        0xd008: "mov w0, w0", 0xd00c: "ret",
    }.items():
        if ops.get(pc) != op:
            raise SystemExit(f"unexpected READ path at {pc:x}")
    print("V322_STOCK common_read=echo_2 separate_read=register")
