from pathlib import Path
import sys

want = []
for i in range(32):
    busy = i % 2
    mask = (0x80000001 if i >= 16 else 0) + (0 if busy else 62)
    trace = 1 if busy else (1234 if i % 8 == 6 else 124)
    want.append(f"V165_RESET {i} {mask:x} {trace} {int(i & 9 == 8)} 1")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V165_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V165_MISMATCH "+mode+" "+str(got[:4]))
print("V165_OK passes=2 rows=32 hardware=0")
