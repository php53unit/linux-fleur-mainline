"""Проверка терминальных ветвей SET в контрольном образе Xiaomi v321."""
from pathlib import Path
import re
import subprocess
import sys

image = Path(sys.argv[1])
subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("stock321.py")),
                str(image), "322"], check=True)
text = subprocess.check_output(["aarch64-linux-gnu-objdump", "-b", "binary", "-maarch64",
                                "-D", "--start-address=0xce1c", "--stop-address=0x1904c",
                                str(image)], text=True)
ops = {int(pc, 16): " ".join(op.split("//")[0].split()) for pc, op in
       re.findall(r"^\s*([0-9a-f]+):\s+[0-9a-f]+\s+(.+)", text, re.M)}
# Диспетчер возвращает весь x0. До проверки флага возможен отдельный
# отказ фильтра региона. Он не является подтверждением блокировки.
for pc, op in {
    0xe164: "mov w0, #0x50b", 0xe168: "movk w0, #0xc200, lsl #16",
    0xe170: "b.eq 0xe330", 0xe340: "bl 0xcedc", 0xceec: "str wzr, [x4]",
    0xe348: "cbz w1, 0xe54c", 0xe54c: "str x0, [x19]",
    0xcf34: "bl 0x18fb0", 0xcf3c: "cbnz x0, 0xcf58",
    0x19028: "mov x0, #0x200c", 0xce38: "mov x0, #0xfffffffffffffffd",
    0xce4c: "mov x0, #0xfffffffffffffffc", 0xced8: "ret",
    0xcea4: "str w4, [x0]", 0xceb0: "str w1, [x3]",
    0xcecc: "mov x0, #0x0",
}.items():
    if ops.get(pc) != op:
        raise SystemExit(f"unexpected SET at {pc:x}")
print("V408_STOCK SET=0 locked=-4 invalid=-3 filter=0x200c read_apc=24")
