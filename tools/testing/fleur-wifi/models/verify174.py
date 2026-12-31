from pathlib import Path
import sys

bits = {0, 1, 12, 13, 15, 16, 17, 18, 19}
want = [f"V174_BIT {i} {int(i in bits)}" for i in range(32)]
for i in range(64):
    pending = {b for b, present in [(19, not i & 1), (15, i & 2), (0, i & 4), (2, i & 8)] if present}
    if i & 20:
        action = 1
    elif 19 in pending:
        action = 3
        pending.remove(19)
    elif 15 not in pending:
        action = 0
    elif pending == {15} and i & 32:
        action = 2
        pending.clear()
    else:
        action = 4
    want.append(f"V174_NEXT {i} {action} {sum(1 << b for b in pending):x}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V174_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V174_MISMATCH "+mode+" "+str(got[:4]))
print("V174_OK passes=2 rows=96 hardware=0")
