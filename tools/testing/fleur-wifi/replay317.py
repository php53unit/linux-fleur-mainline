"""Сравниваем модельные снимки с резервами другой загрузки без доступа к плате."""
from pathlib import Path
import re
import sys

def pools(log, source):
    rows = set(re.findall(rf"^source={source} conn=(\w+) size=(\w+) wifi=(\w+) size=(\w+) emi=unknown$", log, re.M))
    if len(rows) != 1:
        raise SystemExit("regions")
    c, cs, w, ws = (int(x, 16) for x in rows.pop())
    return {27: (c, c + cs - 1), 18: (w, w + ws - 1)}

def snapshot(log):
    packets = re.findall(r"EMI312 (\w+) (\w+) (\w+)$", log, re.M)
    if len(packets) != 8 or packets[:4] != packets[4:]:
        raise SystemExit("repeat")
    result = {}
    for start, end, apc in packets[:4]:
        a, b, rights = (int(x, 16) for x in (start, end, apc))
        key = (a >> 24, b >> 24)
        # Преобразуем абсолютные номера блоков SET в относительные SA и EA.
        result[key] = ((a & 0xffffff) - 0x4000, (b & 0xffffff) - 0x4000, rights & 0xffffff)
    return result

def matches(data, current):
    for region, (start, end) in current.items():
        for group, rights in enumerate((0xb6da28, 0xb6db6d)):
            if data.get((region, group)) != ((start - 0x40000000) >> 16,
                                             (end - 0x40000000) >> 16, rights):
                return False
    return True

board, first, second = (Path(p).read_text() for p in sys.argv[1:])
old, a, b = pools(board, "board"), pools(first, "virt"), pools(second, "virt")
if (old[27][0], old[18][0]) != (a[18][0], a[27][0]) or a == b:
    raise SystemExit("layouts")
for current, other in ((first, second), (second, first)):
    data, stale = snapshot(current), snapshot(other)
    target = pools(current, "virt")
    # Каждая из четырёх групп может относиться к предыдущей загрузке.
    for mask in range(16):
        mixed = {k: stale[k] if mask & (1 << i) else data[k] for i, k in enumerate(sorted(data))}
        if matches(mixed, target) != (mask == 0) or matches(mixed, old):
            raise SystemExit(f"mixed {mask}")
print("V317 mixed_or_stale=30 rejected=30 board_matches=0 identical_replay=indistinguishable")
