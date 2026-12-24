from pathlib import Path
import sys

want = []
for limit in (0, 1, 32):
    for n in (0, 1, 2, 31, 32, 33):
        read, used = min(n + 1, limit), min(n, limit)
        result = "c0010013" if limit and not n else "00000000"
        want.append(f"V216_IST {limit} {n} {read} {used} {n-used} {result}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V216_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V216_MISMATCH "+mode+" "+str(got[:4]))
print("V216_OK passes=2 rows=18 hardware=0")
