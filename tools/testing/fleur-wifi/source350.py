"""Сверка диспетчера и полного обработчика READ в локальном образе v321."""
from pathlib import Path
import runpy
import sys

# stock321 дополнительно проверяет SHA-256 до разбора инструкций.
import re
import subprocess

stock = runpy.run_path(str(Path(__file__).with_name("stock321.py")))
ops = stock["ops"]
text = subprocess.check_output([
    "aarch64-linux-gnu-objdump", "-b", "binary", "-maarch64", "-D",
    "--start-address=0xdf84", "--stop-address=0xe370", sys.argv[1]
], text=True)
for line in text.splitlines():
    match = re.match(r"\s*([0-9a-f]+):\s+[0-9a-f]+\s+(.+)", line)
    if match:
        ops[int(match[1], 16)] = " ".join(match[2].split("//")[0].split())


def check(start, sequence):
    for i, expected in enumerate(sequence):
        pc = start + 4 * i
        if ops.get(pc) != expected:
            raise SystemExit(f"READ mismatch {pc:x}")


check(0xdf84, ["mov w0, #0x261", "movk w0, #0xc200, lsl #16",
               "cmp w8, w0", "b.eq 0xe364"])
check(0xe364, ["ldr w0, [x29, #40]", "bl 0xcfe4", "b 0xe54c"])
check(0xcfe4, ["cmp w0, #0x93c", "b.ls 0xcff4", "mov x0, #0xfffffffffffffffd",
               "b 0xd00c", "mov w1, #0xb000", "movk w1, #0x1021, lsl #16",
               "add w1, w0, w1", "ldr w0, [x1]", "dsb sy", "mov w0, w0", "ret"])
print("V350_STOCK service=0xc2000261 handler=0xcfe4 load=1 stores=0 gps_check=0")
