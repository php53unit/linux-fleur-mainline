"""Независимое декодирование пакетов временного адаптера по журналу гостя."""
import re
import sys
from pathlib import Path

log = Path(sys.argv[1]).read_text()
regions = re.findall(r"^source=virt conn=(\w+) size=(\w+) wifi=(\w+) size=(\w+) emi=unknown$", log, re.M)
if len(regions) != 1:
    raise SystemExit("regions")
conn, csize, wifi, wsize = (int(x, 16) for x in regions[0])
packets = re.findall(r"EMI312 (\w+) (\w+) (\w+)$", log, re.M)
if len(packets) != 8:
    raise SystemExit("count")
for index, words in enumerate(packets):
    start, end, apc = (int(x, 16) for x in words)
    region, base, size = (27, conn, csize) if index % 4 < 2 else (18, wifi, wsize)
    group = 1 - index % 2
    if (start >> 24, end >> 24) != (region, group):
        raise SystemExit("order")
    # Конец последнего блока включён в диапазон защиты.
    if ((start & 0xffffff) << 16, ((end & 0xffffff) + 1) << 16) != (base, base + size):
        raise SystemExit("bounds")
    if apc >> 24 != (128 if index % 4 == 3 else 0):
        raise SystemExit("lock")
    for slot in range(8):
        domain = group * 8 + slot
        if (apc >> (slot * 3)) & 7 != (0 if domain in (0, 2) else 5):
            raise SystemExit("domain")
print("EMI312 packets=8 regions=27,18 groups=1,0 lock=last")
