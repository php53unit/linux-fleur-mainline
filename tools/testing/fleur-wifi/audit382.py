"""Сводка архивных пассивных снимков платы. Только чтение локальных журналов."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
fields_order = ("request", "protect", "ack", "ccif_gated", "domain",
                "sta", "sta2", "ctl", "xo_mode", "vcn18")
states = {}
count = 0
for path in root.rglob("*"):
    if path.suffix not in (".log", ".txt", ".md") or not path.is_file():
        continue
    try:
        text = path.read_text(errors="replace")
    except OSError:
        continue
    for line in text.splitlines():
        if "MIEL_CONSYS_V2 source=board" not in line:
            continue
        fields = dict(re.findall(r"([a-z0-9_]+)=([^ ]+)", line))
        state = tuple(fields.get(name) for name in fields_order)
        states.setdefault(state, []).append(str(path))
        count += 1

expected = ("0", "00000", "50000", "0", "off", "0", "0", "12", "3", "off")
if count == 0 or set(states) != {expected}:
    raise SystemExit({state: len(paths) for state, paths in states.items()})
print(f"V382_ARCHIVE snapshots={count} bus=00000:50000 ccif=0 domain=off")
