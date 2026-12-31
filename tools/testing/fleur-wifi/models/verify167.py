from pathlib import Path
import sys

want = []
for i in range(16):
    count = ((0, 1, 0xfffffffe, 0xffffffff)[i % 4] + (i >= 8)) % (1 << 32)
    reason = 2 if i >= 8 and count else 0
    want.append(f"V167_OWN {i} {4 if i >= 12 else 0} {count} {reason}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V167_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V167_MISMATCH "+mode+" "+str(got[:4]))
print("V167_OK passes=2 rows=16 hardware=0")
