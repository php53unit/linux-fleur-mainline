from pathlib import Path
import sys

import errno

want = []
for i in range(64):
    first = -errno.EBUSY if i & 1 else 0
    released = int(i % 8 in (4, 6))
    retry = bool(i & 8 and (first or released))
    second = (-errno.EBUSY if i & 16 else 0) if retry else 1
    setups = int(first == 0) + int(second == 0)
    active = setups - released
    armed = active and not (i & (32 if retry else 2))
    want.append(f"V180_IRQ {i} {first} {second} {1 + retry} {setups} {released} {active} {int(armed)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V180_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V180_MISMATCH "+mode+" "+str(got[:4]))
print("V180_OK passes=2 rows=64 hardware=0")
