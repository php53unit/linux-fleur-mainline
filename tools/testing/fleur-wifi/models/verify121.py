from pathlib import Path
from itertools import product
import sys

want = []
for lost,t,i,j in product(range(2),range(2),range(5),range(4)):
    pc = ("0 0","ffffffff ffffffff","100 100","100 104","0 104")[i]
    dbg = ("0","1","ffffffff","1d1e")[j]
    idle = "0" if t else "1d1e"
    want.append(f"V121_ROW {lost} {t} {i} {j} {pc} {idle} {dbg} {1-t}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V121_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V121_MISMATCH "+mode+" "+str(got[:4]))
print("V121_OK passes=2 rows=80 hardware=0")
