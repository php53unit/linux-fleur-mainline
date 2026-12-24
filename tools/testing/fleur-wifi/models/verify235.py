from pathlib import Path
import sys

want = []
for pre in (0, 9, 10):
    for post in (0, 9, 10):
        for case in range(4):
            accept = int(case < 2)
            strict = accept if max(pre, post) <= 9 else 0
            want.append(f"V235_SPI {pre} {post} {case} {accept} {strict}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V235_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V235_MISMATCH "+mode+" "+str(got[:4]))
print("V235_OK passes=2 rows=36 hardware=0")
